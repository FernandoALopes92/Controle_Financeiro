"""Dashboard: os 4 cards do mês, monitor de faturas, filtros e isolamento entre famílias.

Como rodar só este arquivo:
    pytest tests/test_rotas_dashboard.py -v
"""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Fatura, Movimentacao, MovimentacaoCartao, OrcamentoMensal

HOJE = date.today()
MES, ANO = HOJE.month, HOJE.year
DIA = date(ANO, MES, 5)


def _dash(contexto_da_pagina, **query):
    texto = "&".join(f"{k}={v}" for k, v in query.items())
    return contexto_da_pagina(f"/dashboard?{texto}", "dashboard.html")


def _mov(db, usuario, familia, conta, categoria, tipo, valor, descricao, data=DIA):
    db.session.add(Movimentacao(usuario_id=usuario.id, familia_id=familia.id, data=data, descricao=descricao,
                                categoria_id=categoria.id if categoria else None, tipo=tipo,
                                valor=Decimal(valor), conta_id=conta.id, pago=True))
    db.session.commit()


@pytest.fixture
def mes_com_dados(db, cartao, conta, usuario, familia, categoria_despesa, categoria_receita):
    """Receita 1000, despesa em conta 200 e compra no cartão 150; mais "ruídos" que NÃO podem contar."""
    _mov(db, usuario, familia, conta, categoria_receita, "receita", "1000.00", "Salário")
    _mov(db, usuario, familia, conta, categoria_despesa, "despesa", "200.00", "Mercado")

    fatura = Fatura(cartao_id=cartao.id, mes=MES, ano=ANO, data_fechamento=DIA, data_vencimento=DIA,
                    status="aberta", saldo=Decimal("150.00"), familia_id=familia.id)
    db.session.add(fatura)
    db.session.commit()

    def compra(descricao, valor):
        db.session.add(MovimentacaoCartao(descricao=descricao, valor=Decimal(valor), data_compra=DIA, cartao_id=cartao.id,
                                          categoria_id=categoria_despesa.id, usuario_id=usuario.id, familia_id=familia.id,
                                          numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id))

    compra("Compra no cartão", "150.00")
    compra("Rotativo transferido p/ próxima fatura", "999.00")   # transporte de saldo: não é compra
    db.session.commit()

    # ruídos que não podem entrar nas despesas/receitas do mês
    _mov(db, usuario, familia, conta, categoria_despesa, "despesa", "700.00", "Fatura Cartão Teste 06/26")
    _mov(db, usuario, familia, conta, categoria_despesa, "despesa", "300.00", "Saída - Transferência para Poupança")
    _mov(db, usuario, familia, conta, categoria_receita, "receita", "400.00", "Reembolso do dentista")
    _mov(db, usuario, familia, conta, categoria_receita, "receita", "50.00", "Rendimento da poupança")


# ---------------------------------------------------------------------------
# Cards do mês
# ---------------------------------------------------------------------------
def test_cards_do_mes(contexto_da_pagina, mes_com_dados):
    ctx = _dash(contexto_da_pagina, mes=MES, ano=ANO)

    assert ctx["receitas_mes"] == 1000.0
    assert ctx["despesas_conta_mes"] == 200.0
    assert ctx["despesas_cartao_mes"] == 150.0
    assert ctx["despesas_totais"] == 350.0
    assert ctx["balanco_mes"] == 650.0


def test_pagamento_de_fatura_transferencia_reembolso_e_rotativo_nao_contam(contexto_da_pagina, mes_com_dados):
    """Pagar a fatura não é uma despesa nova (a compra já foi contada); o rotativo é só transporte de saldo."""
    ctx = _dash(contexto_da_pagina, mes=MES, ano=ANO)

    assert ctx["despesas_conta_mes"] == 200.0            # sem os 700 da "Fatura" nem os 300 da transferência
    assert ctx["despesas_cartao_mes"] == 150.0           # sem os 999 do rotativo
    assert ctx["receitas_mes"] == 1000.0                 # sem reembolso (400) nem rendimento (50)


def test_saldo_total_soma_as_contas_da_familia(contexto_da_pagina, conta, conta_destino, familia_b):
    ctx = _dash(contexto_da_pagina)

    assert ctx["saldo_total"] == float(conta.saldo_atual + conta_destino.saldo_atual)   # sem as contas da família B


def test_outro_mes_zera_os_cards(contexto_da_pagina, mes_com_dados):
    mes_vazio = 1 if MES != 1 else 2
    ctx = _dash(contexto_da_pagina, mes=mes_vazio, ano=ANO)

    assert (ctx["receitas_mes"], ctx["despesas_totais"], ctx["balanco_mes"]) == (0.0, 0.0, 0.0)


def test_dados_de_outra_familia_nao_entram_nos_cards(db, contexto_da_pagina, familia_b):
    db.session.add(Movimentacao(usuario_id=familia_b.usuario.id, familia_id=familia_b.familia.id, data=DIA,
                                descricao="Salário B", categoria_id=familia_b.categoria.id, tipo="receita",
                                valor=Decimal("9999.00"), conta_id=familia_b.conta.id, pago=True))
    db.session.commit()

    assert _dash(contexto_da_pagina, mes=MES, ano=ANO)["receitas_mes"] == 0.0


# ---------------------------------------------------------------------------
# Filtros e metas
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("query", [
    {"mes": 13, "ano": ANO}, {"mes": 0, "ano": ANO}, {"mes": "abc", "ano": "xyz"},
    {"mes": MES, "ano": 1990}, {"mes": MES, "ano": 99999999}, {"mes": "", "ano": ""},
])
def test_filtros_invalidos_caem_no_mes_e_ano_atuais(contexto_da_pagina, query):
    ctx = _dash(contexto_da_pagina, **query)

    assert (ctx["mes_filtro"], ctx["ano_filtro"]) == (MES, ANO)


def test_meta_padrao_e_meta_salva(db, contexto_da_pagina, familia, familia_b):
    assert _dash(contexto_da_pagina, mes=MES, ano=ANO)["meta_percentual"] == 50.0

    db.session.add(OrcamentoMensal(familia_id=familia.id, mes=MES, ano=ANO, meta_poupanca_percentual=Decimal("70.00")))
    db.session.add(OrcamentoMensal(familia_id=familia_b.familia.id, mes=MES, ano=ANO, meta_poupanca_percentual=Decimal("5.00")))
    db.session.commit()

    assert _dash(contexto_da_pagina, mes=MES, ano=ANO)["meta_percentual"] == 70.0


# ---------------------------------------------------------------------------
# Monitor de faturas
# ---------------------------------------------------------------------------
def test_monitor_lista_faturas_atuais(contexto_da_pagina, mes_com_dados):
    ctx = _dash(contexto_da_pagina, mes=MES, ano=ANO)

    assert len(ctx["lista_faturas_atuais"]) == 1
    assert ctx["lista_faturas_atuais"][0]["status"] == "aberta"


def test_monitor_lista_faturas_do_proximo_ciclo(db, contexto_da_pagina, cartao, familia):
    proximo_mes, proximo_ano = (MES + 1, ANO) if MES < 12 else (1, ANO + 1)
    db.session.add(Fatura(cartao_id=cartao.id, mes=proximo_mes, ano=proximo_ano, data_fechamento=DIA,
                          data_vencimento=DIA, status="aberta", saldo=Decimal("80.00"), familia_id=familia.id))
    db.session.commit()

    ctx = _dash(contexto_da_pagina, mes=MES, ano=ANO)

    assert len(ctx["lista_faturas_proximas"]) == 1
    assert ctx["lista_faturas_atuais"] == []


def test_monitor_nao_mostra_fatura_de_outra_familia(contexto_da_pagina, familia_b):
    ctx = _dash(contexto_da_pagina, mes=7, ano=2026)

    assert ctx["lista_faturas_atuais"] == [] and ctx["lista_faturas_proximas"] == []


def test_fatura_paga_com_atraso_aparece_com_os_dias(db, contexto_da_pagina, cartao, familia, conta, usuario, categoria_despesa):
    from app.models import PagamentoFatura

    fatura = Fatura(cartao_id=cartao.id, mes=MES, ano=ANO, data_fechamento=date(ANO, MES, 1),
                    data_vencimento=date(ANO, MES, 10), status="pago", saldo=Decimal("90.00"), familia_id=familia.id)
    db.session.add(fatura)
    db.session.commit()
    db.session.add(MovimentacaoCartao(descricao="Compra", valor=Decimal("90.00"), data_compra=DIA, cartao_id=cartao.id,
                                      categoria_id=categoria_despesa.id, usuario_id=usuario.id, familia_id=familia.id,
                                      numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id))
    db.session.add(PagamentoFatura(usuario_id=usuario.id, conta_id=conta.id, fatura_id=fatura.id,
                                   valor_pago=Decimal("90.00"), data_pagamento=date(ANO, MES, 14), familia_id=familia.id))
    db.session.commit()

    item = _dash(contexto_da_pagina, mes=MES, ano=ANO)["lista_faturas_atuais"][0]

    assert item["status"] == "pago" and item["dias_atraso"] == 4
