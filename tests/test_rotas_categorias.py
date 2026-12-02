"""Rotas de Categorias: criar (principal e sub), editar, desativar, reativar e proteções.

Como rodar só este arquivo:
    pytest tests/test_rotas_categorias.py -v
"""
import pytest

from app.models import Categoria


def _criar(client, **campos):
    dados = {"nome": "Lazer", "tipo": "despesa", "categoria_pai_id": ""}
    dados.update(campos)
    return client.post("/categorias/", data=dados)


@pytest.fixture
def pai(db, familia):
    c = Categoria(nome="Casa", tipo="despesa", familia_id=familia.id)
    db.session.add(c)
    db.session.commit()
    return c


@pytest.fixture
def filha(db, familia, pai):
    c = Categoria(nome="Luz", tipo="despesa", familia_id=familia.id, categoria_pai_id=pai.id)
    db.session.add(c)
    db.session.commit()
    return c


# ---------------------------------------------------------------------------
# Listar / criar
# ---------------------------------------------------------------------------
def test_listar_mostra_categoria_e_subcategoria(client, pai, filha):
    html = client.get("/categorias/").get_data(as_text=True)

    assert "Casa" in html and "Luz" in html


def test_criar_categoria_principal(db, client, flashes):
    _criar(client)

    assert flashes(client)[0] == ("success", "Categoria adicionada com sucesso!")
    nova = Categoria.query.filter_by(nome="Lazer").one()
    assert nova.categoria_pai_id is None and nova.status is True


def test_criar_subcategoria(db, client, pai):
    _criar(client, nome="Água", categoria_pai_id=pai.id)

    assert Categoria.query.filter_by(nome="Água").one().categoria_pai_id == pai.id


@pytest.mark.parametrize("campos", [{"nome": ""}, {"nome": "   "}, {"tipo": ""}])
def test_criar_exige_nome_e_tipo(db, client, flashes, campos):
    _criar(client, **campos)

    assert flashes(client)[0] == ("danger", "Nome e tipo são obrigatórios.")
    assert Categoria.query.count() == 0


@pytest.mark.parametrize("tipo", ["qualquer", "Despesa", "transferencia", "<script>"])
def test_criar_so_aceita_tipo_receita_ou_despesa(db, client, flashes, tipo):
    """O tipo da categoria define o tipo do lançamento: um valor estranho quebraria relatórios e saldos."""
    _criar(client, tipo=tipo)

    assert flashes(client)[0][0] == "danger"
    assert Categoria.query.count() == 0


def test_criar_com_nome_gigante_e_recusado(db, client, flashes):
    _criar(client, nome="x" * 101)

    assert flashes(client)[0][0] == "danger"
    assert Categoria.query.count() == 0


@pytest.mark.parametrize("pai_id", ["abc", "99999", "-1"])
def test_criar_com_pai_invalido_nao_da_erro_500(db, client, flashes, pai_id):
    resposta = _criar(client, categoria_pai_id=pai_id)

    assert resposta.status_code == 302
    assert flashes(client)[0][0] == "danger"
    assert Categoria.query.count() == 0


def test_nao_cria_subcategoria_sob_categoria_de_outra_familia(db, client, flashes, familia_b):
    """Antes a categoria nascia pendurada na família B e aparecia na tela dela."""
    _criar(client, nome="INTRUSA", categoria_pai_id=familia_b.categoria_pai.id)

    assert flashes(client)[0][0] == "danger"
    assert Categoria.query.filter_by(nome="INTRUSA").count() == 0


def test_nao_cria_sub_de_subcategoria(db, client, flashes, filha):
    """A tela só tem 2 níveis (principal > sub): uma "neta" ficaria invisível."""
    _criar(client, nome="Neta", categoria_pai_id=filha.id)

    assert flashes(client)[0][0] == "danger"
    assert Categoria.query.filter_by(nome="Neta").count() == 0


# ---------------------------------------------------------------------------
# Editar
# ---------------------------------------------------------------------------
def _editar(client, categoria, **campos):
    dados = {"nome": categoria.nome, "tipo": categoria.tipo, "categoria_pai_id": categoria.categoria_pai_id or ""}
    dados.update(campos)
    return client.post(f"/categorias/editar/{categoria.id}", data=dados)


def test_editar_categoria(db, client, flashes, pai):
    _editar(client, pai, nome="Moradia")

    assert flashes(client)[0] == ("success", "Categoria atualizada com sucesso!")
    db.session.refresh(pai)
    assert pai.nome == "Moradia"


def test_mover_subcategoria_para_outra_principal(db, client, familia, pai, filha):
    outra = Categoria(nome="Transporte", tipo="despesa", familia_id=familia.id)
    db.session.add(outra)
    db.session.commit()

    _editar(client, filha, categoria_pai_id=outra.id)

    db.session.refresh(filha)
    assert filha.categoria_pai_id == outra.id


def test_transformar_subcategoria_em_principal(db, client, filha):
    _editar(client, filha, categoria_pai_id="")

    db.session.refresh(filha)
    assert filha.categoria_pai_id is None


@pytest.mark.parametrize("campos", [{"nome": ""}, {"tipo": ""}, {"tipo": "xyz"}, {"nome": "y" * 101}])
def test_editar_invalido_nao_altera(db, client, flashes, pai, campos):
    _editar(client, pai, **campos)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(pai)
    assert (pai.nome, pai.tipo) == ("Casa", "despesa")


def test_categoria_nao_pode_ser_pai_de_si_mesma(db, client, flashes, pai):
    _editar(client, pai, categoria_pai_id=pai.id)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(pai)
    assert pai.categoria_pai_id is None


def test_principal_com_filhas_nao_vira_subcategoria(db, client, flashes, familia, pai, filha):
    """Viraria 3 níveis (a "filha" ficaria sem lugar na tela)."""
    outra = Categoria(nome="Transporte", tipo="despesa", familia_id=familia.id)
    db.session.add(outra)
    db.session.commit()

    _editar(client, pai, categoria_pai_id=outra.id)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(pai)
    assert pai.categoria_pai_id is None


def test_editar_nao_aceita_pai_de_outra_familia(db, client, flashes, pai, familia_b):
    _editar(client, pai, categoria_pai_id=familia_b.categoria_pai.id)

    assert flashes(client)[0][0] == "danger"
    db.session.refresh(pai)
    assert pai.categoria_pai_id is None


# ---------------------------------------------------------------------------
# Desativar / reativar
# ---------------------------------------------------------------------------
def test_desativar_principal_desativa_as_filhas(db, client, pai, filha):
    client.post(f"/categorias/excluir/{pai.id}")

    db.session.refresh(pai)
    db.session.refresh(filha)
    assert pai.status is False and filha.status is False


def test_desativar_subcategoria_mantem_a_principal(db, client, pai, filha):
    client.post(f"/categorias/excluir/{filha.id}")

    db.session.refresh(pai)
    db.session.refresh(filha)
    assert filha.status is False and pai.status is True


def test_categoria_desativada_some_da_lista_ativa_e_aparece_nas_desativadas(db, client, pai):
    client.post(f"/categorias/excluir/{pai.id}")

    html = client.get("/categorias/").get_data(as_text=True)
    assert "Categorias desativadas" in html
    assert 'data-cat-nivel="desativada"' in html
    assert 'data-cat-nivel="principal"' not in html


def test_categoria_inexistente_da_404(client):
    assert client.post("/categorias/editar/99999", data={"nome": "x", "tipo": "despesa"}).status_code == 404
    assert client.post("/categorias/excluir/99999").status_code == 404
