"""Rotas de Contas e de Cartões (meios de pagamento): cadastro, edição, exclusão e upload de logo.

Como rodar só este arquivo:
    pytest tests/test_rotas_contas_e_cartoes.py -v
"""
import io
from datetime import date
from decimal import Decimal

import pytest

from app.models import Conta, Fatura, MeioPagamento, MovimentacaoCartao

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(autouse=True)
def pastas_de_logo_temporarias(app, tmp_path):
    """Uploads dos testes vão para uma pasta temporária, nunca para app/static/logos."""
    app.config["UPLOAD_LOGOS_CONTAS"] = str(tmp_path / "contas")
    app.config["UPLOAD_LOGOS_CARTOES"] = str(tmp_path / "cartoes")


# ===========================================================================
# CONTAS
# ===========================================================================
def _nova_conta(client, **campos):
    dados = {"nome": "Poupança", "tipo": "Conta Corrente", "saldo_inicial": "250,50", "data": "2026-01-15"}
    dados.update(campos)
    return client.post("/contas/", data=dados)


def test_listar_contas(client, conta):
    resposta = client.get("/contas/")

    assert resposta.status_code == 200
    assert "Conta Teste" in resposta.get_data(as_text=True)


def test_criar_conta(db, client, flashes):
    resposta = _nova_conta(client)

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("success", "Conta adicionada com sucesso!")
    nova = Conta.query.filter_by(nome="Poupança").one()
    assert nova.saldo_inicial == Decimal("250.50")
    assert nova.saldo_atual == Decimal("250.50")
    assert nova.data == date(2026, 1, 15)


@pytest.mark.parametrize("saldo, esperado", [("1.234,56", "1234.56"), ("100.5", "100.50"), ("-50,25", "-50.25"), ("", "0.00")])
def test_criar_conta_aceita_formatos_de_saldo(db, client, saldo, esperado):
    _nova_conta(client, saldo_inicial=saldo)

    assert Conta.query.filter_by(nome="Poupança").one().saldo_inicial == Decimal(esperado)


@pytest.mark.parametrize("saldo", ["nan", "inf", "-inf", "abc", "1e999", "10,123"])
def test_criar_conta_recusa_saldo_invalido(db, client, flashes, saldo):
    """float("nan") era aceito e gravaria um saldo NaN na conta."""
    _nova_conta(client, saldo_inicial=saldo)

    assert flashes(client)[0][0] == "danger"
    assert Conta.query.filter_by(nome="Poupança").count() == 0


@pytest.mark.parametrize("data", ["15/01/2026", "2026-13-45", "ontem"])
def test_criar_conta_com_data_invalida_nao_da_erro_500(db, client, flashes, data):
    resposta = _nova_conta(client, data=data)

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("danger", "Data inválida.")
    assert Conta.query.filter_by(nome="Poupança").count() == 0


@pytest.mark.parametrize("campos", [{"nome": ""}, {"tipo": ""}])
def test_criar_conta_exige_nome_e_tipo(db, client, flashes, campos):
    _nova_conta(client, **campos)

    assert flashes(client)[0] == ("danger", "Nome e tipo da conta são obrigatórios.")


def test_criar_conta_com_logo(db, client, app, tmp_path):
    dados = {"nome": "Com Logo", "tipo": "Conta Corrente", "saldo_inicial": "0",
             "logo": (io.BytesIO(PNG), "banco.png")}

    client.post("/contas/", data=dados, content_type="multipart/form-data")

    conta = Conta.query.filter_by(nome="Com Logo").one()
    assert conta.logo.endswith(".png")
    assert (tmp_path / "contas" / conta.logo).exists()


def test_criar_conta_com_logo_falsa_e_recusada(db, client, flashes):
    dados = {"nome": "Falsa", "tipo": "Conta Corrente", "saldo_inicial": "0",
             "logo": (io.BytesIO(b"<html><script>x</script></html>"), "banco.png")}

    client.post("/contas/", data=dados, content_type="multipart/form-data")

    assert flashes(client)[0][0] == "danger"
    assert Conta.query.filter_by(nome="Falsa").count() == 0


def test_editar_conta_ajusta_o_saldo_atual_pela_diferenca(db, client, flashes, conta):
    """Corrigir o saldo inicial de 100 para 150 soma +50 ao saldo atual (o histórico é preservado)."""
    conta.saldo_atual = Decimal("80.00")
    db.session.commit()

    client.post(f"/contas/editar/{conta.id}", data={
        "nome": "Renomeada", "tipo": "Poupança", "saldo_inicial": "150,00", "data": "2026-02-01"})

    assert flashes(client)[0] == ("success", "Conta atualizada com sucesso!")
    db.session.refresh(conta)
    assert (conta.nome, conta.tipo) == ("Renomeada", "Poupança")
    assert conta.saldo_inicial == Decimal("150.00")
    assert conta.saldo_atual == Decimal("130.00")


@pytest.mark.parametrize("campos", [{"nome": ""}, {"tipo": ""}])
def test_editar_conta_exige_nome_e_tipo(db, client, flashes, conta, campos):
    """Antes, nome vazio chegava ao banco e estourava erro 500."""
    dados = {"nome": "X", "tipo": "Conta Corrente", "saldo_inicial": "100"}
    dados.update(campos)

    resposta = client.post(f"/contas/editar/{conta.id}", data=dados)

    assert resposta.status_code == 302
    assert flashes(client)[0][0] == "danger"
    db.session.refresh(conta)
    assert conta.nome == "Conta Teste"


@pytest.mark.parametrize("saldo", ["nan", "inf", "abc"])
def test_editar_conta_recusa_saldo_invalido(db, client, flashes, conta, saldo):
    client.post(f"/contas/editar/{conta.id}", data={"nome": "X", "tipo": "Conta Corrente", "saldo_inicial": saldo})

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")


def test_editar_conta_com_data_invalida(db, client, flashes, conta):
    resposta = client.post(f"/contas/editar/{conta.id}", data={
        "nome": "X", "tipo": "Conta Corrente", "saldo_inicial": "100", "data": "31/12/2026"})

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("danger", "Data inválida.")


def test_excluir_conta_sem_uso_apaga_de_verdade(db, client, flashes, conta):
    client.post(f"/contas/excluir/{conta.id}")

    assert "permanentemente" in flashes(client)[0][1]
    assert db.session.get(Conta, conta.id) is None


def test_reativar_conta_inexistente_da_404(client):
    assert client.post("/contas/reativar/99999").status_code == 404


# ===========================================================================
# CARTÕES (meios de pagamento)
# ===========================================================================
def _novo_cartao(client, **campos):
    dados = {"nome": "Nubank", "tipo": "cartao_credito", "limite": "5.000,00",
             "fechamento_dia": "10", "vencimento_dia": "17"}
    dados.update(campos)
    return client.post("/meios_pagamento/", data=dados)


def test_listar_cartoes(client, cartao):
    resposta = client.get("/meios_pagamento/")

    assert resposta.status_code == 200
    assert "Cartão Teste" in resposta.get_data(as_text=True)


def test_criar_cartao(db, client, flashes):
    _novo_cartao(client)

    assert flashes(client)[0] == ("success", "Meio de pagamento criado com sucesso!")
    novo = MeioPagamento.query.filter_by(nome="Nubank").one()
    assert (novo.fechamento_dia, novo.vencimento_dia) == (10, 17)
    assert novo.limite == Decimal("5000.00")


@pytest.mark.parametrize("campos", [
    {"fechamento_dia": "0"}, {"fechamento_dia": "32"}, {"fechamento_dia": "-5"}, {"fechamento_dia": "40"},
    {"vencimento_dia": "0"}, {"vencimento_dia": "99"}, {"vencimento_dia": ""}, {"fechamento_dia": ""},
])
def test_criar_cartao_recusa_dia_fora_de_1_a_31(db, client, flashes, campos):
    """Um dia 40 gravado no cartão faria toda compra nele estourar erro 500 ao calcular a fatura."""
    _novo_cartao(client, **campos)

    assert flashes(client)[0][0] == "danger"
    assert MeioPagamento.query.filter_by(nome="Nubank").count() == 0


@pytest.mark.parametrize("limite", ["nan", "inf", "-100", "abc"])
def test_criar_cartao_recusa_limite_invalido(db, client, flashes, limite):
    _novo_cartao(client, limite=limite)

    assert flashes(client)[0][0] == "danger"
    assert MeioPagamento.query.filter_by(nome="Nubank").count() == 0


def test_criar_cartao_exige_nome(db, client, flashes):
    _novo_cartao(client, nome="")

    assert flashes(client)[0] == ("danger", "Nome e tipo do meio de pagamento são obrigatórios.")


def test_criar_cartao_com_logo(db, client, tmp_path):
    client.post("/meios_pagamento/", content_type="multipart/form-data", data={
        "nome": "ComLogo", "tipo": "cartao_credito", "limite": "100", "fechamento_dia": "5",
        "vencimento_dia": "15", "logo": (io.BytesIO(PNG), "cartao.png")})

    cartao = MeioPagamento.query.filter_by(nome="ComLogo").one()
    assert (tmp_path / "cartoes" / cartao.logo).exists()


def test_editar_cartao(db, client, flashes, cartao):
    client.post(f"/meios_pagamento/editar/{cartao.id}", data={
        "nome": "Renomeado", "tipo": "cartao_credito", "limite": "2.500,50",
        "fechamento_dia": "3", "vencimento_dia": "28"})

    assert flashes(client)[0] == ("success", "Meio de pagamento atualizado com sucesso!")
    db.session.refresh(cartao)
    assert (cartao.nome, cartao.fechamento_dia, cartao.vencimento_dia) == ("Renomeado", 3, 28)
    assert cartao.limite == Decimal("2500.50")


@pytest.mark.parametrize("campos", [{"fechamento_dia": "40"}, {"vencimento_dia": "0"}, {"limite": "nan"}, {"nome": ""}])
def test_editar_cartao_invalido_nao_altera_nada(db, client, flashes, cartao, campos):
    dados = {"nome": "Novo", "tipo": "cartao_credito", "limite": "100", "fechamento_dia": "5", "vencimento_dia": "15"}
    dados.update(campos)

    client.post(f"/meios_pagamento/editar/{cartao.id}", data=dados)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(cartao)
    assert (cartao.nome, cartao.fechamento_dia, cartao.vencimento_dia) == ("Cartão Teste", 10, 20)


def test_editar_cartao_por_get_nao_da_erro_500(client, cartao):
    """O template editar_meio_pagamento.html não existe: GET deve voltar para a lista."""
    resposta = client.get(f"/meios_pagamento/editar/{cartao.id}")

    assert resposta.status_code == 302


def test_excluir_cartao_sem_historico(db, client, flashes, cartao):
    client.post(f"/meios_pagamento/excluir/{cartao.id}")

    assert flashes(client)[0][0] == "success"
    assert db.session.get(MeioPagamento, cartao.id) is None


def test_excluir_cartao_com_compras_e_bloqueado(db, client, flashes, cartao, familia, usuario, categoria_despesa):
    """Antes: erro 500 (ou histórico apagado). Agora: recusa com explicação e nada é perdido."""
    fatura = Fatura(cartao_id=cartao.id, mes=7, ano=2026, data_fechamento=date(2026, 7, 10),
                    data_vencimento=date(2026, 7, 20), status="aberta", saldo=Decimal("10.00"), familia_id=familia.id)
    db.session.add(fatura)
    db.session.commit()
    db.session.add(MovimentacaoCartao(descricao="Compra", valor=Decimal("10.00"), data_compra=date(2026, 7, 3),
                                      cartao_id=cartao.id, categoria_id=categoria_despesa.id, usuario_id=usuario.id,
                                      familia_id=familia.id, numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id))
    db.session.commit()

    resposta = client.post(f"/meios_pagamento/excluir/{cartao.id}")

    assert resposta.status_code == 302
    categoria, mensagem = flashes(client)[0]
    assert categoria == "warning" and "histórico" in mensagem
    assert db.session.get(MeioPagamento, cartao.id) is not None
    assert MovimentacaoCartao.query.count() == 1
