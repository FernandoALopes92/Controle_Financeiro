"""Configuração compartilhada dos testes automatizados.

O pytest carrega este arquivo sozinho (por causa do nome "conftest.py") e
disponibiliza cada função abaixo como uma "fixture" — um pedacinho de
cenário pronto que qualquer teste pode pedir só citando o nome dela como
argumento (veja tests/test_conta_service.py para ver isso em uso).
"""
from datetime import date
from decimal import Decimal

import pytest

from app import create_app
from app.models import db as _db, Familia, Usuario, Conta, Categoria, MeioPagamento


@pytest.fixture
def app():
    """Cria uma instância do Flask App configurada para testes: banco
    SQLite em memória (existe só enquanto o teste roda, depois some),
    criado do zero a cada teste — nunca toca no Postgres real."""
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False,  # não precisamos validar token CSRF nos testes
        # Chave fixa só para testes: sem ela, a sessão (login nos testes de rota)
        # não funciona quando não existe .env — como no GitHub Actions.
        "SECRET_KEY": "chave-somente-para-testes",
    })

    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db(app):
    """Atalho para a sessão do banco (já dentro do contexto do app de teste)."""
    return _db


@pytest.fixture
def familia(db):
    """Cria uma família de teste, pronta para uso."""
    familia = Familia(nome="Família Teste")
    db.session.add(familia)
    db.session.commit()
    return familia


@pytest.fixture
def usuario(db, familia):
    """Cria um usuário de teste, pertencente à família de teste."""
    usuario = Usuario(nome="Usuário Teste", email="teste@teste.com", familia_id=familia.id)
    usuario.set_senha("senha123")
    db.session.add(usuario)
    db.session.commit()
    return usuario


@pytest.fixture
def conta(db, familia, usuario):
    """Cria uma conta de teste com saldo inicial de R$ 100."""
    conta = Conta(
        nome="Conta Teste",
        data=date(2026, 1, 1),
        saldo_inicial=Decimal("100.00"),
        saldo_atual=Decimal("100.00"),
        tipo="Conta Corrente",
        usuario_id=usuario.id,
        familia_id=familia.id,
    )
    db.session.add(conta)
    db.session.commit()
    return conta


@pytest.fixture
def cartao(db, familia, usuario):
    """Cria um cartão de crédito de teste (fecha dia 10, vence dia 20)."""
    cartao = MeioPagamento(
        nome="Cartão Teste",
        tipo="Crédito",
        limite=Decimal("1000.00"),
        fechamento_dia=10,
        vencimento_dia=20,
        usuario_id=usuario.id,
        familia_id=familia.id,
    )
    db.session.add(cartao)
    db.session.commit()
    return cartao


@pytest.fixture
def conta_destino(db, familia, usuario):
    """Segunda conta de teste, usada como destino em transferências."""
    conta = Conta(
        nome="Conta Destino",
        data=date(2026, 1, 1),
        saldo_inicial=Decimal("200.00"),
        saldo_atual=Decimal("200.00"),
        tipo="Conta Corrente",
        usuario_id=usuario.id,
        familia_id=familia.id,
    )
    db.session.add(conta)
    db.session.commit()
    return conta


@pytest.fixture
def categoria_despesa(db, familia):
    """Cria uma categoria de despesa de teste."""
    categoria = Categoria(nome="Mercado", tipo="despesa", familia_id=familia.id)
    db.session.add(categoria)
    db.session.commit()
    return categoria


@pytest.fixture
def categoria_receita(db, familia):
    """Cria uma categoria de receita de teste."""
    categoria = Categoria(nome="Salário", tipo="receita", familia_id=familia.id)
    db.session.add(categoria)
    db.session.commit()
    return categoria


# ---------------------------------------------------------------------------
# Fixtures para testes de ROTA (cliente logado e uma segunda família)
# ---------------------------------------------------------------------------
@pytest.fixture
def client(app, usuario):
    """Cliente de teste já logado como o usuário de teste (família A)."""
    cliente = app.test_client()
    with cliente.session_transaction() as sessao:
        sessao["_user_id"] = str(usuario.id)
        sessao["_fresh"] = True
    return cliente


@pytest.fixture
def familia_b(db):
    """Uma SEGUNDA família completa, com dados de todos os tipos.

    Serve para provar que o usuário da família A nunca enxerga nem altera nada
    da família B. Todos os textos usam o prefixo "ZZFAMB_" para ser fácil procurar
    vazamentos no HTML das páginas.
    """
    from types import SimpleNamespace

    from app.models import (
        Fatura, MovimentacaoCartao, Movimentacao, Transferencia,
    )

    fam = Familia(nome="Família B")
    db.session.add(fam)
    db.session.commit()

    user = Usuario(nome="Usuário B", email="b@b.com", familia_id=fam.id)
    user.set_senha("senhaB123")
    db.session.add(user)
    db.session.commit()

    def nova_conta(nome, saldo):
        c = Conta(nome=nome, data=date(2026, 1, 1), saldo_inicial=Decimal(saldo), saldo_atual=Decimal(saldo),
                  tipo="Conta Corrente", usuario_id=user.id, familia_id=fam.id)
        db.session.add(c)
        db.session.commit()
        return c

    conta_1 = nova_conta("ZZFAMB_Conta_1", "500.00")
    conta_2 = nova_conta("ZZFAMB_Conta_2", "0.00")

    pai = Categoria(nome="ZZFAMB_Pai", tipo="despesa", familia_id=fam.id)
    db.session.add(pai)
    db.session.commit()
    cat = Categoria(nome="ZZFAMB_Categoria", tipo="despesa", familia_id=fam.id, categoria_pai_id=pai.id)
    db.session.add(cat)
    db.session.commit()

    cartao_b = MeioPagamento(nome="ZZFAMB_Cartao", tipo="cartao_credito", limite=Decimal("1000.00"),
                             fechamento_dia=10, vencimento_dia=20, usuario_id=user.id, familia_id=fam.id)
    db.session.add(cartao_b)
    db.session.commit()

    fatura = Fatura(cartao_id=cartao_b.id, mes=7, ano=2026, data_fechamento=date(2026, 7, 10),
                    data_vencimento=date(2026, 7, 20), status="fechada", saldo=Decimal("100.00"),
                    familia_id=fam.id)
    db.session.add(fatura)
    db.session.commit()

    mov_cartao = MovimentacaoCartao(descricao="ZZFAMB_Compra_Cartao", valor=Decimal("100.00"),
                                    data_compra=date(2026, 7, 3), cartao_id=cartao_b.id,
                                    categoria_id=cat.id, usuario_id=user.id, familia_id=fam.id,
                                    numero_parcelas=1, parcela_atual=1, fatura_id=fatura.id)
    mov = Movimentacao(usuario_id=user.id, familia_id=fam.id, data=date(2026, 7, 5),
                       descricao="ZZFAMB_Despesa", categoria_id=cat.id, tipo="despesa",
                       valor=Decimal("50.00"), conta_id=conta_1.id, pago=True)
    transf = Transferencia(usuario_id=user.id, familia_id=fam.id, conta_origem_id=conta_1.id,
                           conta_destino_id=conta_2.id, valor=Decimal("10.00"),
                           data_transferencia=date(2026, 7, 6))
    db.session.add_all([mov_cartao, mov, transf])
    db.session.commit()

    return SimpleNamespace(
        familia=fam, usuario=user, conta=conta_1, conta_2=conta_2, categoria=cat, categoria_pai=pai,
        cartao=cartao_b, fatura=fatura, mov_cartao=mov_cartao, mov=mov, transferencia=transf,
    )


@pytest.fixture
def flashes():
    """Devolve uma função que lê (e limpa) as mensagens flash guardadas na sessão do cliente.

    Uso:  mensagens = flashes(client)  ->  [("success", "Conta adicionada!"), ...]
    Serve para testar a resposta de rotas que redirecionam, sem precisar seguir o redirect.
    """
    def _ler(cliente):
        with cliente.session_transaction() as sessao:
            return [tuple(item) for item in sessao.pop("_flashes", [])]

    return _ler


@pytest.fixture
def contexto_da_pagina(app, client):
    """Devolve uma função (url, nome_do_template) -> variáveis que a rota entregou ao template.

    Testar as VARIÁVEIS (e não o HTML) deixa o teste imune a mudanças visuais.
    """
    from contextlib import contextmanager

    from flask import template_rendered

    @contextmanager
    def capturar():
        gravados = []

        def gravar(sender, template, context, **extra):
            gravados.append((template.name, context))

        template_rendered.connect(gravar, app)
        try:
            yield gravados
        finally:
            template_rendered.disconnect(gravar, app)

    def _obter(url, nome_template):
        with capturar() as gravados:
            resposta = client.get(url)
        assert resposta.status_code == 200, f"{url} respondeu {resposta.status_code}"
        return next(ctx for nome, ctx in gravados if nome == nome_template)

    return _obter
