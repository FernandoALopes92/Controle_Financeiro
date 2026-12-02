"""Rotas de fatura de cartão: fechar, reabrir, pagar, estornar e previsão.

Como rodar só este arquivo:
    pytest tests/test_rotas_faturas.py -v
"""
import json
from datetime import date
from decimal import Decimal

import pytest

from app.models import Conta, Fatura, Movimentacao, MovimentacaoCartao, PagamentoFatura, db as _db


@pytest.fixture
def fatura_aberta(db, cartao, familia, usuario, categoria_despesa):
    fatura = Fatura(cartao_id=cartao.id, mes=7, ano=2026, data_fechamento=date(2026, 7, 10),
                    data_vencimento=date(2026, 7, 20), status="aberta", saldo=Decimal("150.00"),
                    familia_id=familia.id)
    db.session.add(fatura)
    db.session.commit()
    db.session.add(MovimentacaoCartao(
        descricao="Compra", valor=Decimal("150.00"), data_compra=date(2026, 7, 3), cartao_id=cartao.id,
        categoria_id=categoria_despesa.id, usuario_id=usuario.id, familia_id=familia.id,
        numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id,
    ))
    db.session.commit()
    return fatura


@pytest.fixture
def fatura_fechada(db, client, flashes, fatura_aberta):
    client.post(f"/faturas/fatura/{fatura_aberta.id}/fechar")
    flashes(client)  # descarta a mensagem "fatura fechada" para não atrapalhar o teste
    db.session.refresh(fatura_aberta)
    assert fatura_aberta.status == "fechada"
    return fatura_aberta


def _pagar(client, fatura, conta, valor="150,00", data="2026-07-20"):
    return client.post(f"/faturas/fatura/{fatura.id}/pagar",
                       data={"conta_id": conta.id, "valor": valor, "data_pagamento": data})


# ---------------------------------------------------------------------------
# Fechar / reabrir
# ---------------------------------------------------------------------------
def test_fechar_fatura_aberta_gera_conta_a_pagar(db, client, flashes, fatura_aberta):
    resposta = client.post(f"/faturas/fatura/{fatura_aberta.id}/fechar")

    assert resposta.status_code == 302
    assert flashes(client)[0][0] == "success"
    db.session.refresh(fatura_aberta)
    assert fatura_aberta.status == "fechada"
    pendente = Movimentacao.query.filter_by(pago=False).one()
    assert pendente.valor == Decimal("150.00")
    assert pendente.descricao.startswith("Fatura Cartão Teste")


def test_fechar_fatura_ja_fechada_avisa_sem_duplicar(db, client, flashes, fatura_fechada):
    client.post(f"/faturas/fatura/{fatura_fechada.id}/fechar")

    assert flashes(client)[0] == ("info", "Fatura já está fechada.")
    assert Movimentacao.query.filter_by(pago=False).count() == 1


def test_fechar_fatura_zerada_apaga_a_fatura(db, client, flashes, fatura_aberta):
    MovimentacaoCartao.query.delete()
    db.session.commit()

    client.post(f"/faturas/fatura/{fatura_aberta.id}/fechar")

    assert "excluída automaticamente" in flashes(client)[0][1]
    assert db.session.get(Fatura, fatura_aberta.id) is None


def test_reabrir_fatura_fechada_remove_a_conta_a_pagar(db, client, flashes, fatura_fechada):
    client.post(f"/faturas/fatura/{fatura_fechada.id}/reabrir")

    assert flashes(client)[0][0] == "success"
    db.session.refresh(fatura_fechada)
    assert fatura_fechada.status == "aberta"
    assert Movimentacao.query.filter_by(pago=False).count() == 0


def test_reabrir_fatura_ja_aberta_avisa(db, client, flashes, fatura_aberta):
    client.post(f"/faturas/fatura/{fatura_aberta.id}/reabrir")

    assert flashes(client)[0] == ("info", "A fatura já está aberta.")


def test_reabrir_fatura_paga_explica_que_precisa_estornar(db, client, flashes, conta, fatura_fechada):
    """Antes a mensagem era "A fatura já está aberta" mesmo com a fatura PAGA."""
    conta.saldo_atual = Decimal("1000.00")
    db.session.commit()
    _pagar(client, fatura_fechada, conta)
    flashes(client)

    client.post(f"/faturas/fatura/{fatura_fechada.id}/reabrir")

    categoria, mensagem = flashes(client)[0]
    assert categoria == "warning"
    assert "estorn" in mensagem.lower()
    db.session.refresh(fatura_fechada)
    assert fatura_fechada.status == "pago"


def test_fatura_inexistente_da_404(client):
    assert client.post("/faturas/fatura/99999/fechar").status_code == 404
    assert client.post("/faturas/fatura/99999/pagar").status_code == 404


# ---------------------------------------------------------------------------
# Pagar
# ---------------------------------------------------------------------------
def test_pagar_fatura_total(db, client, flashes, conta, fatura_fechada):
    conta.saldo_atual = Decimal("1000.00")
    db.session.commit()

    _pagar(client, fatura_fechada, conta, valor="150,00")

    assert flashes(client)[0] == ("success", "Fatura paga com sucesso.")
    db.session.refresh(fatura_fechada)
    db.session.refresh(conta)
    assert fatura_fechada.status == "pago"
    assert conta.saldo_atual == Decimal("850.00")
    assert PagamentoFatura.query.one().valor_pago == Decimal("150.00")
    paga = Movimentacao.query.filter_by(pago=True, conta_id=conta.id).one()  # a conta a pagar virou paga
    assert paga.valor == Decimal("150.00")


def test_pagar_fatura_com_milhar_formatado_em_real(db, client, flashes, conta, fatura_fechada):
    """O campo aceita "1.234,56" (ponto de milhar + vírgula decimal)."""
    fatura_fechada.saldo = Decimal("1234.56")
    conta.saldo_atual = Decimal("5000.00")
    db.session.commit()

    _pagar(client, fatura_fechada, conta, valor="1.234,56")

    assert flashes(client)[0] == ("success", "Fatura paga com sucesso.")
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("3765.44")


def test_pagar_fatura_parcial_rola_o_resto_para_a_proxima(db, client, flashes, conta, fatura_fechada):
    conta.saldo_atual = Decimal("1000.00")
    db.session.commit()

    _pagar(client, fatura_fechada, conta, valor="100,00")

    categoria, mensagem = flashes(client)[0]
    assert categoria == "warning" and "R$ 50.00 rolados" in mensagem
    db.session.refresh(fatura_fechada)
    assert fatura_fechada.status == "pago_parcial"
    proxima = Fatura.query.filter_by(mes=8, ano=2026).one()
    assert proxima.saldo == Decimal("50.00")


def test_pagar_com_saldo_insuficiente_nao_altera_nada(db, client, flashes, conta, fatura_fechada):
    """A conta de teste tem R$ 100 e a fatura é de R$ 150."""
    _pagar(client, fatura_fechada, conta, valor="150,00")

    assert flashes(client)[0] == ("danger", "Saldo insuficiente na conta selecionada.")
    db.session.refresh(conta)
    db.session.refresh(fatura_fechada)
    assert conta.saldo_atual == Decimal("100.00")
    assert fatura_fechada.status == "fechada"
    assert PagamentoFatura.query.count() == 0


def test_pagar_fatura_aberta_e_recusado(db, client, flashes, conta, fatura_aberta):
    _pagar(client, fatura_aberta, conta, valor="10,00")

    assert flashes(client)[0] == ("warning", "A fatura precisa estar fechada para ser paga.")


@pytest.mark.parametrize("valor", ["-100", "-0,01", "0", "0,00", "NaN", "Infinity", "abc", "1e999"])
def test_pagar_com_valor_invalido_nao_mexe_no_dinheiro(db, client, flashes, conta, fatura_fechada, valor):
    """Antes, um pagamento NEGATIVO era aceito e AUMENTAVA o saldo da conta."""
    _pagar(client, fatura_fechada, conta, valor=valor)

    categoria, _ = flashes(client)[0]
    assert categoria == "danger"
    db.session.refresh(conta)
    db.session.refresh(fatura_fechada)
    assert conta.saldo_atual == Decimal("100.00")
    assert fatura_fechada.status == "fechada"
    assert PagamentoFatura.query.count() == 0


@pytest.mark.parametrize("dados", [
    {"valor": "10", "data_pagamento": "2026-07-20"},
    {"conta_id": "1", "data_pagamento": "2026-07-20"},
    {"conta_id": "1", "valor": "10"},
])
def test_pagar_com_campo_faltando(client, flashes, fatura_fechada, dados):
    client.post(f"/faturas/fatura/{fatura_fechada.id}/pagar", data=dados)

    assert flashes(client)[0] == ("danger", "Todos os campos são obrigatórios.")


@pytest.mark.parametrize("data", ["20/07/2026", "2026-13-45", "ontem"])
def test_pagar_com_data_invalida(client, flashes, conta, fatura_fechada, data):
    _pagar(client, fatura_fechada, conta, data=data)

    assert flashes(client)[0][0] == "danger"
    assert PagamentoFatura.query.count() == 0


def test_pagar_com_conta_inexistente(client, flashes, fatura_fechada):
    client.post(f"/faturas/fatura/{fatura_fechada.id}/pagar",
                data={"conta_id": 999, "valor": "10,00", "data_pagamento": "2026-07-20"})

    assert flashes(client)[0] == ("danger", "Conta selecionada inválida.")


# ---------------------------------------------------------------------------
# Estornar
# ---------------------------------------------------------------------------
def test_estornar_pagamento_devolve_o_dinheiro_e_reabre_a_conta_a_pagar(db, client, flashes, conta, fatura_fechada):
    conta.saldo_atual = Decimal("1000.00")
    db.session.commit()
    _pagar(client, fatura_fechada, conta, valor="150,00")
    flashes(client)

    client.post(f"/faturas/fatura/{fatura_fechada.id}/estornar")

    assert flashes(client)[0][0] == "success"
    db.session.refresh(conta)
    db.session.refresh(fatura_fechada)
    assert conta.saldo_atual == Decimal("1000.00")
    assert fatura_fechada.status == "fechada"
    assert PagamentoFatura.query.count() == 0
    pendente = Movimentacao.query.filter_by(pago=False).one()
    assert pendente.valor == Decimal("150.00")


def test_estornar_pagamento_parcial_remove_o_rotativo(db, client, flashes, conta, fatura_fechada):
    conta.saldo_atual = Decimal("1000.00")
    db.session.commit()
    _pagar(client, fatura_fechada, conta, valor="100,00")
    flashes(client)

    client.post(f"/faturas/fatura/{fatura_fechada.id}/estornar")

    db.session.refresh(conta)
    db.session.refresh(fatura_fechada)
    assert conta.saldo_atual == Decimal("1000.00")
    assert fatura_fechada.saldo == Decimal("150.00")
    proxima = Fatura.query.filter_by(mes=8, ano=2026).one()
    assert proxima.saldo == Decimal("0.00")


def test_estornar_fatura_sem_pagamento_avisa(client, flashes, fatura_fechada):
    client.post(f"/faturas/fatura/{fatura_fechada.id}/estornar")

    assert flashes(client)[0] == ("warning", "Esta fatura não possui pagamentos para estornar.")


# ---------------------------------------------------------------------------
# Previsão de fatura (JSON) e nome da fatura
# ---------------------------------------------------------------------------
def _prever(client, corpo):
    return client.post("/faturas/prever_fatura", data=json.dumps(corpo), content_type="application/json")


def test_prever_fatura_devolve_opcoes(client, cartao):
    resposta = _prever(client, {"data_compra": "2026-07-03", "meio_pagamento_id": cartao.id})

    assert resposta.status_code == 200
    assert len(resposta.get_json()["opcoes"]) >= 1


@pytest.mark.parametrize("corpo", [
    {"data_compra": "2026-07-03"},
    {"meio_pagamento_id": 1},
    {"data_compra": "03/07/2026", "meio_pagamento_id": 1},
    {"data_compra": "2026-07-03", "meio_pagamento_id": "abc"},
])
def test_prever_fatura_com_dados_ruins_da_400(client, corpo):
    assert _prever(client, corpo).status_code == 400


def test_prever_fatura_com_cartao_inexistente_da_404(client):
    assert _prever(client, {"data_compra": "2026-07-03", "meio_pagamento_id": 999}).status_code == 404


def test_nome_da_fatura(client):
    assert client.get("/faturas/fatura_nome/7/2026").get_json() == {"texto": "Julho/2026 (Fatura Original)"}
    assert client.get("/faturas/fatura_nome/13/2026").get_json()["texto"].startswith("Desconhecido")


# ---------------------------------------------------------------------------
# Campo de valor do modal "Pagar fatura": máscara de moeda como nos outros campos
# ---------------------------------------------------------------------------
def test_modal_de_pagar_usa_campo_de_texto_com_mascara_de_moeda(client, fatura_fechada):
    """Era <input type="number">: o navegador tratava o ponto como decimal e não deixava digitar a vírgula."""
    import re

    html = client.get("/cartao/mov_cartao?mes=7&ano=2026").get_data(as_text=True)

    campo = re.search(rf'<input[^>]*id="valor_{fatura_fechada.id}"[^>]*>', html, re.S).group(0)
    assert 'type="text"' in campo and 'type="number"' not in campo
    assert "data-mascara-moeda" in campo
    assert f'data-fatura-id="{fatura_fechada.id}"' in campo
    assert 'value="150,00"' in campo        # já no formato brasileiro (o ponto do banco vira vírgula)


@pytest.mark.parametrize("digitado", ["900,5", "1.000,01", "10", "1.234,56"])
def test_pagar_aceita_o_que_a_mascara_envia(db, client, conta, fatura_fechada, digitado):
    """Formatos que o campo mascarado envia: sem milhar ("900,5", "10") e com milhar ("1.000,01")."""
    fatura_fechada.saldo = Decimal("5000.00")
    conta.saldo_atual = Decimal("6000.00")
    db.session.commit()

    _pagar(client, fatura_fechada, conta, valor=digitado)

    db.session.refresh(conta)
    pago = Decimal(digitado.replace(".", "").replace(",", "."))
    assert conta.saldo_atual == Decimal("6000.00") - pago
