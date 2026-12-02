"""Tela de Relatórios: totais do ano, filtros e metas de poupança.

Os testes lêem os valores que a rota entrega ao template (não o HTML), então não
quebram se o visual mudar.

Como rodar só este arquivo:
    pytest tests/test_rotas_relatorios.py -v
"""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import pytest
from flask import template_rendered

from app.models import Fatura, Movimentacao, MovimentacaoCartao, OrcamentoMensal


@contextmanager
def contexto_do_template(app):
    """Captura as variáveis que a rota passou para render_template."""
    gravados = []

    def gravar(sender, template, context, **extra):
        gravados.append((template.name, context))

    template_rendered.connect(gravar, app)
    try:
        yield gravados
    finally:
        template_rendered.disconnect(gravar, app)


def _relatorio(app, client, **query):
    with contexto_do_template(app) as gravados:
        resposta = client.get("/relatorios", query_string=query)
    assert resposta.status_code == 200
    return next(ctx for nome, ctx in gravados if nome == "navbar/relatorios.html")


def _mov(db, usuario, familia, conta, categoria, tipo, valor, data=date(2026, 7, 5), descricao="Lançamento"):
    db.session.add(Movimentacao(usuario_id=usuario.id, familia_id=familia.id, data=data, descricao=descricao,
                                categoria_id=categoria.id if categoria else None, tipo=tipo, valor=Decimal(valor),
                                conta_id=conta.id, pago=True))
    db.session.commit()


@pytest.fixture
def ano_com_dados(db, cartao, conta, usuario, familia, categoria_despesa, categoria_receita):
    """Julho/2026: receita 1000, despesa em conta 200, compra no cartão 150 e o pagamento dessa fatura (150)."""
    _mov(db, usuario, familia, conta, categoria_receita, "receita", "1000.00", descricao="Salário")
    _mov(db, usuario, familia, conta, categoria_despesa, "despesa", "200.00", descricao="Mercado")
    fatura = Fatura(cartao_id=cartao.id, mes=7, ano=2026, data_fechamento=date(2026, 7, 10),
                    data_vencimento=date(2026, 7, 20), status="pago", saldo=Decimal("150.00"), familia_id=familia.id)
    db.session.add(fatura)
    db.session.commit()
    db.session.add(MovimentacaoCartao(descricao="Compra", valor=Decimal("150.00"), data_compra=date(2026, 7, 3),
                                      cartao_id=cartao.id, categoria_id=categoria_despesa.id, usuario_id=usuario.id,
                                      familia_id=familia.id, numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id))
    # o pagamento da fatura sai da conta SEM categoria: não pode contar de novo como despesa
    _mov(db, usuario, familia, conta, None, "despesa", "150.00", data=date(2026, 7, 20), descricao="Fatura Cartão Teste 07/26")
    db.session.commit()


# ---------------------------------------------------------------------------
# Totais
# ---------------------------------------------------------------------------
def test_totais_do_ano(app, client, ano_com_dados):
    ctx = _relatorio(app, client, ano=2026)

    assert ctx["total_receitas_ano"] == 1000.0
    assert ctx["total_despesas_ano"] == 350.0   # 200 na conta + 150 no cartão; o pagamento da fatura NÃO conta
    assert ctx["sobra_ano"] == 650.0
    assert ctx["total_receitas_mes"][7] == 1000.0
    assert ctx["total_gastos_contas_ano"] == 200.0
    assert ctx["gastos_por_cartao"]["Cartão: Cartão Teste"]["total"] == 150.0


def test_receitas_por_categoria_e_descricao(app, client, ano_com_dados):
    ctx = _relatorio(app, client, ano=2026)

    categoria = ctx["receitas_por_categoria"]["Mercado"] if "Mercado" in ctx["receitas_por_categoria"] else None
    assert categoria is None  # "Mercado" é categoria de despesa
    assert "Salário" in str(ctx["receitas_por_categoria"])


@pytest.mark.parametrize("descricao", ["Reembolso do plano", "Rendimento da poupança", "Dividendos de ações"])
def test_reembolso_rendimento_e_dividendo_nao_contam_como_receita(db, app, client, usuario, familia, conta, categoria_receita, descricao):
    _mov(db, usuario, familia, conta, categoria_receita, "receita", "500.00", descricao=descricao)

    assert _relatorio(app, client, ano=2026)["total_receitas_ano"] == 0.0


def test_meta_de_poupanca_cumprida_ou_nao(app, client, ano_com_dados):
    ctx = _relatorio(app, client, ano=2026)

    # meta padrão 50% de 1000 = 500; sobra de julho = 650 -> cumpriu
    assert ctx["meta_valor_mes"][7] == 500.0
    assert ctx["cumpriu_meta"][7] is True
    assert ctx["cumpriu_meta"][8] is None   # sem receita no mês: não dá para avaliar


def test_outra_familia_nao_entra_nos_totais(db, app, client, ano_com_dados, familia_b, categoria_receita):
    db.session.add(Movimentacao(usuario_id=familia_b.usuario.id, familia_id=familia_b.familia.id, data=date(2026, 7, 5),
                                descricao="Salário B", categoria_id=familia_b.categoria.id, tipo="receita",
                                valor=Decimal("9999.00"), conta_id=familia_b.conta.id, pago=True))
    db.session.commit()

    assert _relatorio(app, client, ano=2026)["total_receitas_ano"] == 1000.0


# ---------------------------------------------------------------------------
# Filtro de ano
# ---------------------------------------------------------------------------
def test_ano_sem_dados_zera_tudo(app, client, ano_com_dados):
    ctx = _relatorio(app, client, ano=2027)

    assert ctx["ano_filtro"] == 2027
    assert ctx["total_receitas_ano"] == 0.0 and ctx["total_despesas_ano"] == 0.0


@pytest.mark.parametrize("ano, esperado", [("2020", 2026), ("1", 2026), ("-5", 2026)])
def test_ano_anterior_a_2026_vira_2026(app, client, ano, esperado):
    assert _relatorio(app, client, ano=ano)["ano_filtro"] == esperado


@pytest.mark.parametrize("ano", ["abc", "", "20x6", "2026.5"])
def test_ano_invalido_nao_da_erro(app, client, ano):
    assert _relatorio(app, client, ano=ano)["ano_filtro"] >= 2026


# ---------------------------------------------------------------------------
# Metas de poupança (POST)
# ---------------------------------------------------------------------------
def test_salvar_metas(db, app, client, flashes, familia):
    resposta = client.post("/relatorios?ano=2026", data={"ano": "2026", "meta_7": "60", "meta_8": "35,5"})

    assert resposta.status_code == 302
    assert flashes(client)[0] == ("success", "Painel e metas atualizados com sucesso!")
    metas = {o.mes: o.meta_poupanca_percentual for o in OrcamentoMensal.query.filter_by(familia_id=familia.id)}
    assert metas == {7: Decimal("60.00"), 8: Decimal("35.50")}
    assert _relatorio(app, client, ano=2026)["meta_meses"][7] == 60.0


def test_salvar_meta_de_novo_atualiza_sem_duplicar(db, client, familia):
    client.post("/relatorios", data={"ano": "2026", "meta_7": "60"})
    client.post("/relatorios", data={"ano": "2026", "meta_7": "70"})

    orcamentos = OrcamentoMensal.query.filter_by(familia_id=familia.id, mes=7, ano=2026).all()
    assert len(orcamentos) == 1 and orcamentos[0].meta_poupanca_percentual == Decimal("70.00")


@pytest.mark.parametrize("meta", ["abc", "nan", "inf", "-5", "101", "1000", "10,123"])
def test_meta_invalida_e_recusada_sem_salvar_nada(db, client, flashes, meta):
    """"abc" dava erro 500; "nan" e 1000 chegavam ao banco (a coluna aceita no máximo 999,99)."""
    resposta = client.post("/relatorios", data={"ano": "2026", "meta_6": "40", "meta_7": meta})

    assert resposta.status_code == 302
    categoria, mensagem = flashes(client)[0]
    assert categoria == "danger" and "0 e 100" in mensagem
    assert OrcamentoMensal.query.count() == 0   # nada é salvo se uma meta estiver errada


def test_metas_de_outra_familia_nao_aparecem(db, app, client, familia_b):
    db.session.add(OrcamentoMensal(familia_id=familia_b.familia.id, mes=7, ano=2026, meta_poupanca_percentual=Decimal("99.00")))
    db.session.commit()

    assert _relatorio(app, client, ano=2026)["meta_meses"][7] == 50.0
