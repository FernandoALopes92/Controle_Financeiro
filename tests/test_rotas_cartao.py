"""Rotas do Cartão: listagem com filtros, nova compra, editar, excluir e consulta.

Como rodar só este arquivo:
    pytest tests/test_rotas_cartao.py -v
"""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Fatura, MovimentacaoCartao

AJAX = {"X-Requested-With": "XMLHttpRequest"}


def _compra(client, cartao, categoria, ajax=True, **campos):
    dados = {"descricao": "ZZCOMPRA_Teste", "valor": "100,00", "data": "2026-07-03", "meio_pagamento_id": cartao.id,
             "categoria_id": categoria.id, "fatura_mes_ano": "7-2026", "tipo_pagamento": "avista",
             "numero_parcelas": "1", "replicar": "nao"}
    dados.update(campos)
    return client.post("/cartao/mov_cartao/nova", data=dados, headers=AJAX if ajax else {})


@pytest.fixture
def compra(db, client, cartao, categoria_despesa):
    """Uma compra à vista de R$ 100 na fatura de julho/2026."""
    resposta = _compra(client, cartao, categoria_despesa)
    assert resposta.status_code == 200
    return MovimentacaoCartao.query.one()


# ---------------------------------------------------------------------------
# Nova compra
# ---------------------------------------------------------------------------
def test_compra_a_vista_por_ajax(db, client, cartao, categoria_despesa):
    resposta = _compra(client, cartao, categoria_despesa)

    assert resposta.status_code == 200 and resposta.get_json()["sucesso"] is True
    mov = MovimentacaoCartao.query.one()
    assert mov.valor == Decimal("100.00") and mov.fatura.mes == 7 and mov.fatura.ano == 2026


def test_compra_sem_ajax_redireciona_com_mensagem(client, flashes, cartao, categoria_despesa):
    resposta = _compra(client, cartao, categoria_despesa, ajax=False)

    assert resposta.status_code == 302
    assert flashes(client)[0][0] == "success"


def test_compra_parcelada_pelo_valor_total(db, client, cartao, categoria_despesa):
    _compra(client, cartao, categoria_despesa, tipo_pagamento="parcelado", tipo_valor="total",
            valor="300,00", numero_parcelas="3")

    movs = MovimentacaoCartao.query.order_by(MovimentacaoCartao.parcela_atual).all()
    assert [m.valor for m in movs] == [Decimal("100.00")] * 3
    assert [(m.fatura.mes, m.fatura.ano) for m in movs] == [(7, 2026), (8, 2026), (9, 2026)]
    assert len({m.compra_grupo_id for m in movs}) == 1


@pytest.mark.parametrize("parcelas", ["0", "-3", "121", "1000000"])
def test_numero_de_parcelas_fora_do_limite_e_recusado(db, client, cartao, categoria_despesa, parcelas):
    """Sem limite, "1000000" criaria um milhão de lançamentos e "0" daria divisão por zero."""
    resposta = _compra(client, cartao, categoria_despesa, tipo_pagamento="parcelado", tipo_valor="total",
                       valor="300,00", numero_parcelas=parcelas)

    assert resposta.status_code == 400
    assert "parcelas inválido" in resposta.get_json()["erro"]
    assert MovimentacaoCartao.query.count() == 0


def test_estorno_grava_valor_negativo(db, client, cartao, categoria_despesa):
    _compra(client, cartao, categoria_despesa, valor="50,00", is_estorno="true")

    assert MovimentacaoCartao.query.one().valor == Decimal("-50.00")


@pytest.mark.parametrize("valor", ["NaN", "Infinity", "abc", "", "1e999", "10,123"])
def test_compra_com_valor_invalido(db, client, cartao, categoria_despesa, valor):
    resposta = _compra(client, cartao, categoria_despesa, valor=valor)

    assert resposta.status_code == 400 and MovimentacaoCartao.query.count() == 0


@pytest.mark.parametrize("valor", ["0", "-5"])
def test_compra_com_valor_zero_ou_negativo_e_recusada(db, client, cartao, categoria_despesa, valor):
    """O sinal negativo vem do marcador Estorno, nunca do valor digitado."""
    resposta = _compra(client, cartao, categoria_despesa, valor=valor)

    assert resposta.status_code == 400 and "maior que zero" in resposta.get_json()["erro"]
    assert MovimentacaoCartao.query.count() == 0


@pytest.mark.parametrize("campos", [
    {"data": "03/07/2026"}, {"data": "2026-02-30"}, {"data": ""},
    {"meio_pagamento_id": "abc"}, {"categoria_id": "xyz"}, {"numero_parcelas": "dois"},
])
def test_compra_com_dados_digitados_errado_da_400_e_nao_500(db, client, cartao, categoria_despesa, campos):
    resposta = _compra(client, cartao, categoria_despesa, **campos)

    assert resposta.status_code == 400
    assert MovimentacaoCartao.query.count() == 0


def test_compra_sem_descricao_da_400(client):
    resposta = client.post("/cartao/mov_cartao/nova", headers=AJAX,
                           data={"valor": "10", "data": "2026-07-03", "meio_pagamento_id": 1, "categoria_id": 1})

    assert resposta.status_code == 400


@pytest.mark.parametrize("fatura", ["", "7/2026", "abc", "13-2026", "0-2026", "7-1999", "7-2026-1"])
def test_compra_com_fatura_invalida_nao_da_erro_500(db, client, cartao, categoria_despesa, fatura):
    resposta = _compra(client, cartao, categoria_despesa, fatura_mes_ano=fatura)

    assert resposta.status_code == 400
    assert MovimentacaoCartao.query.count() == 0


def test_compra_em_cartao_inexistente(db, client, cartao, categoria_despesa):
    resposta = client.post("/cartao/mov_cartao/nova", headers=AJAX, data={
        "descricao": "X", "valor": "10", "data": "2026-07-03", "meio_pagamento_id": 9999,
        "categoria_id": categoria_despesa.id, "fatura_mes_ano": "7-2026", "tipo_pagamento": "avista"})

    assert resposta.status_code == 400


def test_compra_em_fatura_fechada_e_barrada(db, client, flashes, cartao, categoria_despesa, compra):
    client.post(f"/faturas/fatura/{compra.fatura_id}/fechar")
    flashes(client)

    resposta = _compra(client, cartao, categoria_despesa, descricao="Tarde demais")

    assert resposta.status_code == 400
    assert MovimentacaoCartao.query.count() == 1


def test_pagina_de_nova_compra_por_get(client, cartao, categoria_despesa):
    resposta = client.get("/cartao/mov_cartao/nova")

    assert resposta.status_code == 200


# ---------------------------------------------------------------------------
# Listagem e filtros
# ---------------------------------------------------------------------------
def test_listagem_mostra_a_compra_do_mes(client, compra):
    html = client.get("/cartao/mov_cartao?mes=7&ano=2026").get_data(as_text=True)

    assert "ZZCOMPRA_Teste" in html


def test_listagem_de_outro_mes_nao_mostra(client, compra):
    assert "ZZCOMPRA_Teste" not in client.get("/cartao/mov_cartao?mes=8&ano=2026").get_data(as_text=True)


def test_filtro_por_cartao(client, compra, cartao):
    com = client.get(f"/cartao/mov_cartao?mes=7&ano=2026&cartao_id={cartao.id}").get_data(as_text=True)
    sem = client.get("/cartao/mov_cartao?mes=7&ano=2026&cartao_id=99999").get_data(as_text=True)

    assert "ZZCOMPRA_Teste" in com and "ZZCOMPRA_Teste" not in sem


def test_filtro_por_categoria(client, compra, categoria_despesa):
    com = client.get(f"/cartao/mov_cartao?mes=7&ano=2026&categoria_id={categoria_despesa.id}").get_data(as_text=True)
    sem = client.get("/cartao/mov_cartao?mes=7&ano=2026&categoria_id=99999").get_data(as_text=True)

    assert "ZZCOMPRA_Teste" in com and "ZZCOMPRA_Teste" not in sem


@pytest.mark.parametrize("query", ["cartao_id=abc", "categoria_id=xyz", "cartao_id=&categoria_id=", "cartao_id=-1"])
def test_filtros_invalidos_nao_dao_erro(client, compra, query):
    assert client.get(f"/cartao/mov_cartao?mes=7&ano=2026&{query}").status_code == 200


# ---------------------------------------------------------------------------
# Consultar / editar / excluir
# ---------------------------------------------------------------------------
def test_obter_compra_por_ajax(client, compra, cartao, categoria_despesa):
    dados = client.get(f"/cartao/mov_cartao/editar/{compra.id}", headers=AJAX).get_json()

    assert dados["descricao"] == "ZZCOMPRA_Teste" and dados["meio_pagamento_id"] == cartao.id
    assert dados["fatura_id_mes"] == 7 and dados["tem_proximas"] is False


def test_obter_compra_sem_ajax_redireciona(client, compra):
    assert client.get(f"/cartao/mov_cartao/editar/{compra.id}").status_code == 302


def test_pagina_de_edicao_por_get(client, compra):
    assert client.get(f"/cartao/mov_cartao/{compra.id}/edit").status_code == 200


def _editar(client, compra, **campos):
    dados = {"descricao": "ZZCOMPRA_Teste", "valor": "100,00", "data": "2026-07-03", "meio_pagamento_id": compra.cartao_id,
             "categoria_id": compra.categoria_id, "fatura_mes_ano": "7-2026"}
    dados.update(campos)
    return client.post(f"/cartao/mov_cartao/{compra.id}/edit", data=dados, headers=AJAX)


def test_editar_compra(db, client, compra):
    resposta = _editar(client, compra, descricao="Supermercado", valor="123,45")

    assert resposta.status_code == 200 and resposta.get_json()["sucesso"] is True
    db.session.refresh(compra)
    assert (compra.descricao, compra.valor) == ("Supermercado", Decimal("123.45"))


@pytest.mark.parametrize("campos", [
    {"valor": "abc"}, {"valor": "NaN"}, {"data": "03/07/2026"}, {"data": "2026-02-30"},
    {"meio_pagamento_id": "x"}, {"categoria_id": "y"},
])
def test_editar_com_dados_invalidos_da_400_sem_alterar(db, client, compra, campos):
    resposta = _editar(client, compra, **campos)

    assert resposta.status_code == 400
    db.session.refresh(compra)
    assert (compra.descricao, compra.valor) == ("ZZCOMPRA_Teste", Decimal("100.00"))


def test_excluir_compra_por_ajax(db, client, compra):
    resposta = client.post(f"/cartao/mov_cartao/{compra.id}/excluir", headers=AJAX)

    assert resposta.status_code == 200 and resposta.get_json()["sucesso"] is True
    assert MovimentacaoCartao.query.count() == 0


def test_excluir_compra_sem_ajax_volta_para_a_listagem(client, flashes, compra):
    resposta = client.post(f"/cartao/mov_cartao/{compra.id}/excluir?ano=2026&mes=7")

    assert resposta.status_code == 302 and "mes=7" in resposta.headers["Location"]
    assert flashes(client)[0] == ("success", "Exclusão realizada com sucesso.")


def test_excluir_todas_as_parcelas(db, client, cartao, categoria_despesa):
    _compra(client, cartao, categoria_despesa, tipo_pagamento="parcelado", tipo_valor="total",
            valor="300,00", numero_parcelas="3")
    primeira = MovimentacaoCartao.query.order_by(MovimentacaoCartao.parcela_atual).first()

    client.post(f"/cartao/mov_cartao/{primeira.id}/excluir", data={"excluir_todas": "true"}, headers=AJAX)

    assert MovimentacaoCartao.query.count() == 0


def test_nao_exclui_compra_de_fatura_fechada(db, client, flashes, compra):
    client.post(f"/faturas/fatura/{compra.fatura_id}/fechar")
    flashes(client)

    resposta = client.post(f"/cartao/mov_cartao/{compra.id}/excluir", headers=AJAX)

    assert resposta.status_code == 400
    assert MovimentacaoCartao.query.count() == 1


def test_nao_edita_compra_de_fatura_fechada(db, client, flashes, compra):
    client.post(f"/faturas/fatura/{compra.fatura_id}/fechar")
    flashes(client)

    resposta = _editar(client, compra, valor="1,00")

    assert resposta.status_code == 400
    db.session.refresh(compra)
    assert compra.valor == Decimal("100.00")


@pytest.mark.parametrize("descricao", ["Rotativo transferido p/ próxima fatura", "Saldo pendente fatura 06/2026"])
def test_lancamento_automatico_nao_pode_ser_editado_nem_excluido(db, client, compra, descricao):
    compra.descricao = descricao
    db.session.commit()

    assert _editar(client, compra, valor="1,00").status_code == 400
    assert client.post(f"/cartao/mov_cartao/{compra.id}/excluir", headers=AJAX).status_code == 400
    assert client.get(f"/cartao/mov_cartao/editar/{compra.id}", headers=AJAX).status_code == 400
    assert MovimentacaoCartao.query.count() == 1


def test_fatura_original_da_compra(client, compra):
    dados = client.get(f"/cartao/fatura_original/{compra.id}").get_json()

    assert dados == {"mes": 7, "ano": 2026, "texto_fatura": "Julho/2026 (Fatura Original)"}


def test_compra_inexistente_da_404(client):
    assert client.get("/cartao/fatura_original/99999").status_code == 404
    assert client.post("/cartao/mov_cartao/99999/excluir").status_code == 404
    assert client.get("/cartao/mov_cartao/99999/edit").status_code == 404
