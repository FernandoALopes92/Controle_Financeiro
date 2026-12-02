"""Rotas de Movimentações (lançamentos nas contas): lista, criar, ver, editar e excluir.

Como rodar só este arquivo:
    pytest tests/test_rotas_movimentacoes.py -v
"""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Conta, Movimentacao, Transferencia


def _criar(client, **campos):
    dados = {"data": "2026-07-05", "descricao": "Almoço", "valor": "30,00", "pago": "true", "replicar": "nao"}
    dados.update(campos)
    return client.post("/movimentacoes/nova", data=dados)


@pytest.fixture
def despesa(db, client, conta, categoria_despesa, flashes):
    """Uma despesa paga de R$ 30 em julho/2026 (a conta fica com R$ 70)."""
    _criar(client, categoria_id=categoria_despesa.id, conta_id=conta.id)
    flashes(client)
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("70.00")
    return Movimentacao.query.one()


@pytest.fixture
def fatura_pendente(db, familia, usuario):
    """A linha "Fatura ..." que o fechamento de fatura cria em contas a pagar: NÃO tem conta."""
    mov = Movimentacao(usuario_id=usuario.id, familia_id=familia.id, data=date(2026, 7, 20),
                       descricao="Fatura Cartão Teste 07/26", categoria_id=None, tipo="despesa",
                       valor=Decimal("150.00"), conta_id=None, pago=False)
    db.session.add(mov)
    db.session.commit()
    return mov


# ---------------------------------------------------------------------------
# Lista
# ---------------------------------------------------------------------------
def test_lista_mostra_so_o_mes_filtrado(despesa, client):
    julho = client.get("/movimentacoes/?mes=7&ano=2026").get_data(as_text=True)
    agosto = client.get("/movimentacoes/?mes=8&ano=2026").get_data(as_text=True)

    assert "Almoço" in julho
    assert "Almoço" not in agosto


@pytest.mark.parametrize("query", [
    "", "mes=abc&ano=xyz", "mes=0&ano=0", "mes=99&ano=2026", "mes=-1", "ano=99999999999",
    "aba=transferencias", "aba=qualquer-coisa", "aba=movimentacoes&mes=7&ano=2026",
])
def test_lista_resiste_a_parametros_estranhos(client, query):
    assert client.get(f"/movimentacoes/?{query}").status_code == 200


def test_lista_mostra_transferencias_na_aba_certa(db, client, conta, conta_destino, usuario, familia):
    db.session.add(Transferencia(usuario_id=usuario.id, familia_id=familia.id, conta_origem_id=conta.id,
                                 conta_destino_id=conta_destino.id, valor=Decimal("12.34"),
                                 data_transferencia=date(2026, 7, 6)))
    db.session.commit()

    html = client.get("/movimentacoes/?aba=transferencias&mes=7&ano=2026").get_data(as_text=True)

    assert "12,34" in html


def test_pagina_nova_movimentacao_por_get_nao_da_erro_500(client):
    """O template form_movimentacao.html não existe mais: GET volta para a lista."""
    resposta = client.get("/movimentacoes/nova")

    assert resposta.status_code == 302
    assert "/movimentacoes/" in resposta.headers["Location"]


# ---------------------------------------------------------------------------
# Criar
# ---------------------------------------------------------------------------
def test_criar_despesa_paga_debita_a_conta(db, client, flashes, conta, categoria_despesa):
    _criar(client, categoria_id=categoria_despesa.id, conta_id=conta.id)

    assert flashes(client)[0][0] == "success"
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("70.00")


def test_criar_receita_paga_credita_a_conta(db, client, conta, categoria_receita):
    _criar(client, descricao="Salário", valor="1.000,00", categoria_id=categoria_receita.id, conta_id=conta.id)

    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("1100.00")


def test_criar_despesa_pendente_nao_mexe_no_saldo(db, client, conta, categoria_despesa):
    _criar(client, pago="false", categoria_id=categoria_despesa.id, conta_id=conta.id)

    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")
    assert Movimentacao.query.one().pago is False


@pytest.mark.parametrize("faltando", ["data", "descricao", "categoria_id", "valor", "conta_id"])
def test_criar_exige_todos_os_campos(db, client, flashes, conta, categoria_despesa, faltando):
    campos = {"categoria_id": categoria_despesa.id, "conta_id": conta.id}
    campos[faltando] = ""

    _criar(client, **campos)

    assert flashes(client)[0] == ("danger", "Todos os campos são obrigatórios.")
    assert Movimentacao.query.count() == 0


@pytest.mark.parametrize("data", ["05/07/2026", "2026-02-30", "hoje"])
def test_criar_com_data_invalida(db, client, flashes, conta, categoria_despesa, data):
    _criar(client, data=data, categoria_id=categoria_despesa.id, conta_id=conta.id)

    assert flashes(client)[0] == ("danger", "Data inválida.")


def test_criar_com_categoria_ou_conta_inexistente(db, client, flashes, conta, categoria_despesa):
    _criar(client, categoria_id=9999, conta_id=conta.id)
    assert flashes(client)[0] == ("danger", "Categoria inválida ou sem tipo.")

    _criar(client, categoria_id=categoria_despesa.id, conta_id=9999)
    assert flashes(client)[0][0] == "danger"
    assert Movimentacao.query.count() == 0


def test_criar_em_conta_inativa_e_recusado(db, client, flashes, conta, categoria_despesa):
    conta.status = False
    db.session.commit()

    _criar(client, categoria_id=categoria_despesa.id, conta_id=conta.id)

    assert flashes(client)[0][0] == "danger"
    assert Movimentacao.query.count() == 0


# ---------------------------------------------------------------------------
# Ver (JSON)
# ---------------------------------------------------------------------------
def test_json_da_movimentacao(client, despesa, conta, categoria_despesa):
    dados = client.get(f"/movimentacoes/{despesa.id}/json").get_json()

    assert dados == {"id": despesa.id, "data": "2026-07-05", "descricao": "Almoço",
                     "categoria_id": categoria_despesa.id, "valor": "30.00",
                     "conta_id": conta.id, "pago": True}


def test_json_de_movimentacao_inexistente_da_404(client):
    assert client.get("/movimentacoes/99999/json").status_code == 404


# ---------------------------------------------------------------------------
# Editar
# ---------------------------------------------------------------------------
def _editar(client, mov, **campos):
    dados = {"data": "2026-07-05", "descricao": "Almoço", "valor": "30,00", "pago": "true",
             "categoria_id": mov.categoria_id, "conta_id": mov.conta_id}
    dados.update(campos)
    return client.post(f"/movimentacoes/{mov.id}/editar", data=dados)


def test_editar_valor_ajusta_o_saldo_pela_diferenca(db, client, flashes, conta, despesa):
    _editar(client, despesa, valor="45,50")

    assert flashes(client)[0] == ("success", "Movimentação atualizada com sucesso!")
    db.session.refresh(conta)
    db.session.refresh(despesa)
    assert despesa.valor == Decimal("45.50")
    assert conta.saldo_atual == Decimal("54.50")


def test_editar_para_pendente_devolve_o_dinheiro(db, client, conta, despesa):
    _editar(client, despesa, pago="false")

    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")


def test_editar_trocando_de_conta_move_o_efeito(db, client, conta, conta_destino, despesa):
    _editar(client, despesa, conta_id=conta_destino.id)

    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("100.00")
    assert conta_destino.saldo_atual == conta_destino.saldo_inicial - Decimal("30.00")


@pytest.mark.parametrize("campos, mensagem", [
    ({"valor": "NaN"}, "Valor inválido"),
    ({"valor": "0"}, "Valor inválido"),
    ({"valor": "-5"}, "Valor inválido"),
    ({"data": "31/07/2026"}, "Data inválida."),
    ({"descricao": ""}, "Todos os campos são obrigatórios."),
    ({"categoria_id": 9999}, "Categoria inválida."),
])
def test_editar_invalido_nao_altera_nada(db, client, flashes, conta, despesa, campos, mensagem):
    _editar(client, despesa, **campos)

    categoria, texto = flashes(client)[0]
    assert categoria == "danger" and mensagem in texto
    db.session.refresh(conta)
    db.session.refresh(despesa)
    assert despesa.valor == Decimal("30.00")
    assert conta.saldo_atual == Decimal("70.00")


def test_editar_movimentacao_de_conta_inativa_e_recusado(db, client, flashes, conta, despesa):
    conta.status = False
    db.session.commit()

    _editar(client, despesa, valor="1,00")

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(despesa)
    assert despesa.valor == Decimal("30.00")


def test_editar_linha_de_fatura_e_bloqueado_sem_erro_500(db, client, flashes, fatura_pendente, categoria_despesa, conta):
    """A linha "Fatura ..." (sem conta) devia ser BLOQUEADA com aviso; dava erro 500."""
    resposta = client.post(f"/movimentacoes/{fatura_pendente.id}/editar", data={
        "data": "2026-07-20", "descricao": "Fatura Hackeada", "valor": "1,00", "pago": "true",
        "categoria_id": categoria_despesa.id, "conta_id": conta.id})

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("warning", "Faturas devem ser manipuladas no módulo de Cartões.")
    db.session.refresh(fatura_pendente)
    assert fatura_pendente.valor == Decimal("150.00")


def test_editar_linha_de_fatura_por_ajax_devolve_403_json(client, fatura_pendente, categoria_despesa, conta):
    resposta = client.post(f"/movimentacoes/{fatura_pendente.id}/editar", headers={"X-Requested-With": "XMLHttpRequest"},
                           data={"data": "2026-07-20", "descricao": "X", "valor": "1", "categoria_id": categoria_despesa.id,
                                 "conta_id": conta.id})

    assert resposta.status_code == 403
    assert "Cartões" in resposta.get_json()["erro"]


# ---------------------------------------------------------------------------
# Excluir
# ---------------------------------------------------------------------------
def test_excluir_despesa_paga_devolve_o_dinheiro(db, client, flashes, conta, despesa):
    resposta = client.post(f"/movimentacoes/{despesa.id}/excluir")

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("success", "Movimentação excluída com sucesso!")
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")
    assert Movimentacao.query.count() == 0


def test_excluir_por_ajax_devolve_json(client, despesa):
    resposta = client.post(f"/movimentacoes/{despesa.id}/excluir", headers={"X-Requested-With": "XMLHttpRequest"})

    assert resposta.status_code == 200
    assert "excluída" in resposta.get_json()["mensagem"]


def test_excluir_linha_de_fatura_e_bloqueado_sem_erro_500(db, client, flashes, fatura_pendente):
    resposta = client.post(f"/movimentacoes/{fatura_pendente.id}/excluir")

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("warning", "Faturas devem ser manipuladas no módulo de Cartões.")
    assert db.session.get(Movimentacao, fatura_pendente.id) is not None


def test_excluir_linha_de_fatura_por_ajax_devolve_403(client, fatura_pendente):
    resposta = client.post(f"/movimentacoes/{fatura_pendente.id}/excluir", headers={"X-Requested-With": "XMLHttpRequest"})

    assert resposta.status_code == 403


def test_excluir_movimentacao_de_conta_inativa_e_recusado(db, client, flashes, conta, despesa):
    conta.status = False
    db.session.commit()

    client.post(f"/movimentacoes/{despesa.id}/excluir")

    assert flashes(client)[0][0] == "danger"
    assert Movimentacao.query.count() == 1
