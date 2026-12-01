"""Toda rota do app (menos login/index/arquivos estáticos) exige estar logado.

O teste percorre a lista de rotas do Flask sozinho: se alguém criar uma rota nova
e esquecer o @login_required, este teste falha.

Como rodar só este arquivo:
    pytest tests/test_rotas_autenticacao.py -v
"""
import pytest

ROTAS_PUBLICAS = {"static", "index", "auth.login"}


def _rotas_protegidas(app):
    rotas = []
    for regra in app.url_map.iter_rules():
        if regra.endpoint in ROTAS_PUBLICAS:
            continue
        metodos = regra.methods - {"HEAD", "OPTIONS"}
        metodo = "GET" if "GET" in metodos else "POST"
        # troca <int:id>, <int:mes> etc. por 1
        caminho = regra.rule
        for argumento in regra.arguments:
            caminho = caminho.replace(f"<int:{argumento}>", "1")
        rotas.append(pytest.param(metodo, caminho, id=f"{metodo} {regra.rule}"))
    return rotas


def pytest_generate_tests(metafunc):
    if "metodo" in metafunc.fixturenames and "caminho" in metafunc.fixturenames:
        from app import create_app

        app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "SECRET_KEY": "x"})
        metafunc.parametrize("metodo, caminho", [p.values for p in _rotas_protegidas(app)],
                             ids=[p.id for p in _rotas_protegidas(app)])


def test_rota_exige_login(app, metodo, caminho):
    resposta = app.test_client().open(caminho, method=metodo)

    assert resposta.status_code == 302, f"{metodo} {caminho} respondeu {resposta.status_code} sem login"
    assert "/auth/login" in resposta.headers["Location"]


def test_ha_rotas_suficientes_na_lista(app):
    """Garante que a lista automática não ficou vazia por engano."""
    assert len(_rotas_protegidas(app)) >= 25
