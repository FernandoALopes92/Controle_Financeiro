"""Rotas de Transferência entre contas: criar, editar e excluir.

Como rodar só este arquivo:
    pytest tests/test_rotas_transferencias.py -v
"""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Transferencia


def _transferir(client, origem, destino, valor="40,00", data="2026-07-06", **extra):
    dados = {"conta_origem": origem.id, "conta_destino": destino.id, "valor": valor, "data": data,
             "descricao": "Reserva"}
    dados.update(extra)
    return client.post("/transferencias/nova", data=dados)


@pytest.fixture
def transferencia(db, client, flashes, conta, conta_destino):
    """Uma transferência já feita: conta 100 -> 60 e destino +40."""
    _transferir(client, conta, conta_destino, valor="40,00")
    flashes(client)
    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("60.00")
    return Transferencia.query.one()


# ---------------------------------------------------------------------------
# Criar
# ---------------------------------------------------------------------------
def test_transferir_move_o_dinheiro(db, client, flashes, conta, conta_destino):
    saldo_destino = conta_destino.saldo_atual

    resposta = _transferir(client, conta, conta_destino, valor="40,00")

    assert resposta.status_code == 302 and "aba=transferencias" in resposta.headers["Location"]
    assert flashes(client)[0][0] == "success"
    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("60.00")
    assert conta_destino.saldo_atual == saldo_destino + Decimal("40.00")
    assert Transferencia.query.one().valor == Decimal("40.00")


def test_transferir_aceita_valor_com_milhar(db, client, conta, conta_destino):
    conta.saldo_atual = Decimal("5000.00")
    db.session.commit()

    _transferir(client, conta, conta_destino, valor="1.234,56")

    assert Transferencia.query.one().valor == Decimal("1234.56")


def test_transferir_para_a_mesma_conta_e_recusado(db, client, flashes, conta):
    _transferir(client, conta, conta)

    assert flashes(client)[0] == ("danger", "A conta de origem e destino devem ser diferentes.")
    assert Transferencia.query.count() == 0


def test_transferir_mais_do_que_o_saldo_e_recusado(db, client, flashes, conta, conta_destino):
    _transferir(client, conta, conta_destino, valor="100,01")

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")
    assert Transferencia.query.count() == 0


@pytest.mark.parametrize("valor", ["0", "-10", "NaN", "Infinity", "abc", "1e999", "10,123"])
def test_transferir_valor_invalido(db, client, flashes, conta, conta_destino, valor):
    _transferir(client, conta, conta_destino, valor=valor)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("100.00")
    assert Transferencia.query.count() == 0


@pytest.mark.parametrize("faltando", ["conta_origem", "conta_destino", "valor", "data"])
def test_transferir_exige_todos_os_campos(db, client, flashes, conta, conta_destino, faltando):
    _transferir(client, conta, conta_destino, **{faltando: ""})

    assert flashes(client)[0] == ("danger", "Todos os campos são obrigatórios.")


@pytest.mark.parametrize("data", ["06/07/2026", "2026-02-30", "ontem"])
def test_transferir_com_data_invalida(db, client, flashes, conta, conta_destino, data):
    _transferir(client, conta, conta_destino, data=data)

    assert flashes(client)[0] == ("danger", "Data inválida.")
    assert Transferencia.query.count() == 0


@pytest.mark.parametrize("origem, destino", [("abc", "1"), ("1", "xyz")])
def test_transferir_com_conta_nao_numerica(client, flashes, origem, destino):
    client.post("/transferencias/nova", data={"conta_origem": origem, "conta_destino": destino,
                                              "valor": "10", "data": "2026-07-06"})

    assert flashes(client)[0][0] == "danger"


def test_transferir_com_conta_inexistente(db, client, flashes, conta):
    client.post("/transferencias/nova", data={"conta_origem": conta.id, "conta_destino": 9999,
                                              "valor": "10", "data": "2026-07-06"})

    assert flashes(client)[0][0] == "danger"
    assert Transferencia.query.count() == 0


def test_transferir_com_conta_inativa(db, client, flashes, conta, conta_destino):
    conta_destino.status = False
    db.session.commit()

    _transferir(client, conta, conta_destino)

    assert "inativas" in flashes(client)[0][1]
    assert Transferencia.query.count() == 0


def test_get_na_pagina_de_nova_transferencia_volta_para_a_lista(client):
    assert client.get("/transferencias/nova").status_code == 302


def test_listar_transferencias_redireciona_para_a_aba(client):
    resposta = client.get("/transferencias/")

    assert resposta.status_code == 302 and "aba=transferencias" in resposta.headers["Location"]


# ---------------------------------------------------------------------------
# Editar
# ---------------------------------------------------------------------------
def _editar(client, transf, **campos):
    dados = {"conta_origem": transf.conta_origem_id, "conta_destino": transf.conta_destino_id,
             "valor": "40,00", "data": "2026-07-06", "descricao": "Reserva"}
    dados.update(campos)
    return client.post(f"/transferencias/editar/{transf.id}", data=dados)


def test_editar_valor_ajusta_os_dois_saldos(db, client, flashes, conta, conta_destino, transferencia):
    destino_antes = conta_destino.saldo_atual

    _editar(client, transferencia, valor="25,00")

    assert flashes(client)[0][0] == "success"
    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("75.00")
    assert conta_destino.saldo_atual == destino_antes - Decimal("15.00")
    assert Transferencia.query.one().valor == Decimal("25.00")


def test_editar_para_a_mesma_conta_e_recusado(db, client, flashes, conta, transferencia):
    _editar(client, transferencia, conta_destino=conta.id, conta_origem=conta.id)

    assert flashes(client)[0] == ("danger", "A conta de origem e destino devem ser diferentes.")


@pytest.mark.parametrize("valor, mensagem", [
    ("0", "maior que zero"), ("-5", "maior que zero"), ("NaN", "Valor inválido"), ("abc", "Valor inválido"),
])
def test_editar_valor_invalido_nao_altera(db, client, flashes, conta, transferencia, valor, mensagem):
    _editar(client, transferencia, valor=valor)

    categoria, texto = flashes(client)[0]
    assert categoria == "danger" and mensagem in texto
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("60.00")


def test_editar_com_data_invalida(client, flashes, transferencia):
    _editar(client, transferencia, data="31/07/2026")

    assert flashes(client)[0] == ("danger", "Data inválida.")


def test_editar_exige_todos_os_campos(client, flashes, transferencia):
    _editar(client, transferencia, valor="")

    assert flashes(client)[0] == ("danger", "Todos os campos são obrigatórios.")


def test_editar_para_valor_maior_que_o_saldo_e_recusado(db, client, flashes, conta, transferencia):
    _editar(client, transferencia, valor="500,00")

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("60.00")


# ---------------------------------------------------------------------------
# Excluir
# ---------------------------------------------------------------------------
def test_excluir_devolve_o_dinheiro(db, client, flashes, conta, conta_destino, transferencia):
    destino_antes = conta_destino.saldo_atual

    resposta = client.post(f"/transferencias/transferencias/excluir/{transferencia.id}")

    assert resposta.status_code == 302
    assert flashes(client)[0][0] == "success"
    db.session.refresh(conta)
    db.session.refresh(conta_destino)
    assert conta.saldo_atual == Decimal("100.00")
    assert conta_destino.saldo_atual == destino_antes - Decimal("40.00")
    assert Transferencia.query.count() == 0


def test_excluir_volta_para_a_pagina_de_origem(client, transferencia):
    resposta = client.post(f"/transferencias/transferencias/excluir/{transferencia.id}",
                           headers={"Referer": "http://localhost/movimentacoes/?aba=transferencias&mes=7"})

    assert resposta.headers["Location"].endswith("aba=transferencias&mes=7")


def test_excluir_com_conta_inativa_e_recusado(db, client, flashes, conta_destino, transferencia):
    conta_destino.status = False
    db.session.commit()

    client.post(f"/transferencias/transferencias/excluir/{transferencia.id}")

    assert flashes(client)[0][0] == "danger"
    assert Transferencia.query.count() == 1


def test_transferencia_inexistente_da_404(client):
    assert client.post("/transferencias/transferencias/excluir/99999").status_code == 404
    assert client.post("/transferencias/editar/99999", data={}).status_code == 404
