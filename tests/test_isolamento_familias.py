"""Isolamento entre famílias: o usuário da família A NUNCA enxerga nem altera
dados da família B, em nenhuma rota que recebe um id.

Para cada rota o teste chama o id de um recurso da família B (logado como A) e confere:
  1. a resposta é "não encontrado/negado/redirecionamento" (nunca 200 com dados, nunca 500);
  2. nada da família B mudou no banco.

Como rodar só este arquivo:
    pytest tests/test_isolamento_familias.py -v
"""
import json

import pytest

from decimal import Decimal

from app.models import Categoria, Conta, Fatura, MeioPagamento, Movimentacao, MovimentacaoCartao, Transferencia


def _estado(b):
    """Foto dos dados da família B (se qualquer campo mudar, a foto muda)."""
    def campos(obj, *nomes):
        return None if obj is None else tuple(str(getattr(obj, n)) for n in nomes)

    from app.models import db

    return {
        "conta": campos(db.session.get(Conta, b.conta.id), "nome", "saldo_atual", "status"),
        "categoria": campos(db.session.get(Categoria, b.categoria.id), "nome", "status"),
        "cartao": campos(db.session.get(MeioPagamento, b.cartao.id), "nome", "limite", "fechamento_dia"),
        "fatura": campos(db.session.get(Fatura, b.fatura.id), "status", "saldo"),
        "mov": campos(db.session.get(Movimentacao, b.mov.id), "descricao", "valor", "pago"),
        "mov_cartao": campos(db.session.get(MovimentacaoCartao, b.mov_cartao.id), "descricao", "valor"),
        "transferencia": campos(db.session.get(Transferencia, b.transferencia.id), "valor"),
        "pagamentos": str(db.session.query(Fatura).count()),
    }


FORM_VALIDO = {
    "nome": "HACKEADO", "tipo": "cartao_credito", "limite": "1", "fechamento_dia": "5", "vencimento_dia": "15",
    "saldo_inicial": "1", "data": "2026-07-01", "descricao": "HACKEADO", "valor": "1,00",
    "conta_id": "1", "categoria_id": "1", "pago": "true", "conta_origem": "1", "conta_destino": "2",
    "data_compra": "2026-07-01", "data_pagamento": "2026-07-20",
}

# (método, modelo da URL). Os {nomes} viram o id do recurso da família B.
ROTAS_COM_ID = [
    ("POST", "/contas/editar/{conta}"),
    ("POST", "/contas/excluir/{conta}"),
    ("POST", "/contas/reativar/{conta}"),
    ("POST", "/categorias/editar/{categoria}"),
    ("POST", "/categorias/excluir/{categoria}"),
    ("POST", "/categorias/reativar/{categoria}"),
    ("GET", "/meios_pagamento/editar/{cartao}"),
    ("POST", "/meios_pagamento/editar/{cartao}"),
    ("POST", "/meios_pagamento/excluir/{cartao}"),
    ("POST", "/faturas/fatura/{fatura}/fechar"),
    ("POST", "/faturas/fatura/{fatura}/reabrir"),
    ("POST", "/faturas/fatura/{fatura}/pagar"),
    ("POST", "/faturas/fatura/{fatura}/estornar"),
    ("GET", "/movimentacoes/{mov}/json"),
    ("POST", "/movimentacoes/{mov}/editar"),
    ("POST", "/movimentacoes/{mov}/excluir"),
    ("GET", "/cartao/mov_cartao/editar/{mov_cartao}"),
    ("GET", "/cartao/mov_cartao/{mov_cartao}/edit"),
    ("POST", "/cartao/mov_cartao/{mov_cartao}/edit"),
    ("POST", "/cartao/mov_cartao/{mov_cartao}/excluir"),
    ("GET", "/cartao/fatura_original/{mov_cartao}"),
    ("POST", "/transferencias/editar/{transferencia}"),
    ("POST", "/transferencias/transferencias/excluir/{transferencia}"),
]


def _url(modelo, b):
    return modelo.format(
        conta=b.conta.id, categoria=b.categoria.id, cartao=b.cartao.id, fatura=b.fatura.id,
        mov=b.mov.id, mov_cartao=b.mov_cartao.id, transferencia=b.transferencia.id,
    )


@pytest.mark.parametrize("metodo, modelo", ROTAS_COM_ID, ids=[f"{m} {u}" for m, u in ROTAS_COM_ID])
def test_familia_a_nao_acessa_nem_altera_recurso_da_familia_b(client, familia_b, metodo, modelo):
    antes = _estado(familia_b)
    url = _url(modelo, familia_b)

    resposta = client.open(url, method=metodo, data=dict(FORM_VALIDO) if metodo == "POST" else None)

    assert resposta.status_code in (302, 403, 404), f"{metodo} {url} respondeu {resposta.status_code}"
    corpo = resposta.get_data(as_text=True)
    assert "ZZFAMZZFAMB_" not in corpo, "dado da família B apareceu na resposta"
    assert "HACKEADO" not in corpo
    assert _estado(familia_b) == antes, f"{metodo} {url} alterou dados da família B"


def test_prever_fatura_com_cartao_de_outra_familia_da_404(client, familia_b):
    resposta = client.post(
        "/faturas/prever_fatura",
        data=json.dumps({"data_compra": "2026-07-01", "meio_pagamento_id": familia_b.cartao.id}),
        content_type="application/json",
    )

    assert resposta.status_code == 404


def test_nova_movimentacao_com_conta_de_outra_familia_nao_grava(db, client, familia_b):
    """Mesmo sabendo o id da conta/categoria da família B, o lançamento não pode ser criado nelas."""
    antes = _estado(familia_b)

    client.post("/movimentacoes/nova", data={
        "data": "2026-07-01", "descricao": "HACKEADO", "categoria_id": familia_b.categoria.id,
        "valor": "10,00", "conta_id": familia_b.conta.id, "pago": "true", "replicar": "nao",
    })

    assert Movimentacao.query.filter_by(descricao="HACKEADO").count() == 0
    assert _estado(familia_b) == antes


def test_nova_transferencia_usando_conta_de_outra_familia_nao_move_dinheiro(db, client, conta, familia_b):
    antes = _estado(familia_b)

    resposta = client.post("/transferencias/nova", data={
        "conta_origem": familia_b.conta.id, "conta_destino": conta.id, "valor": "100,00", "data": "2026-07-01",
    })

    assert resposta.status_code == 302
    assert Transferencia.query.count() == 1  # só a que já existia na família B
    db.session.refresh(conta)
    assert conta.saldo_atual == Decimal("100.00")
    assert _estado(familia_b) == antes


@pytest.mark.parametrize("url", ["/movimentacoes/", "/contas/", "/categorias/", "/meios_pagamento/",
                                 "/cartao/mov_cartao", "/dashboard", "/relatorios",
                                 "/movimentacoes/?aba=transferencias", "/movimentacoes/?mes=7&ano=2026",
                                 "/cartao/mov_cartao?mes=7&ano=2026", "/dashboard?mes=7&ano=2026",
                                 "/relatorios?ano=2026", "/cartao/mov_cartao/nova"])
def test_paginas_de_listagem_nao_vazam_dados_da_familia_b(client, familia_b, url):
    resposta = client.get(url)

    assert resposta.status_code == 200, f"{url} respondeu {resposta.status_code}"
    assert "ZZFAMZZFAMB_" not in resposta.get_data(as_text=True), f"{url} mostrou dado da família B"
