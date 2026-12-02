"""Testes da verificação de commit (tools/verificar_commit.py).

Cobrem as regras (funções puras) e o uso real contra um repositório Git temporário.

Como rodar só este arquivo:
    pytest tests/test_verificar_commit.py -v
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "verificar_commit.py"

_spec = importlib.util.spec_from_file_location("verificar_commit", SCRIPT)
vc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vc)


# ---------------------------------------------------------------------------
# Regra 1: arquivos proibidos pelo nome
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "caminho",
    [".env", "pasta/.env", ".env.local", ".env.production", "backup.sql", "dump.DUMP",
     "banco.sqlite3", "dados.db", "copia.bak", "tools\\banco.db"],
)
def test_arquivos_proibidos(caminho):
    assert vc.caminho_proibido(caminho) is not None


@pytest.mark.parametrize("caminho", [".env.example", "app/models.py", "migrations/env.py", "README.md", "docs/db.md"])
def test_arquivos_permitidos(caminho):
    assert vc.caminho_proibido(caminho) is None


# ---------------------------------------------------------------------------
# Regra 2: dados colados no importador
# ---------------------------------------------------------------------------
def test_importador_com_dados_e_detectado():
    codigo = 'x = 1\ndados_brutos = """\n25/nov\tMercado\tLazer\tNubank\t R$ 2,72\n"""\n'
    assert vc.dados_colados_no_importador(codigo) is True


@pytest.mark.parametrize("codigo", [
    'dados_brutos = """\n"""\n',
    'dados_brutos = """   \n\n   """\n',
    'dados_brutos = """"""\n',
    "x = 1  # sem a variável\n",
])
def test_importador_vazio_e_aceito(codigo):
    assert vc.dados_colados_no_importador(codigo) is False


def test_importador_com_aspas_simples_tambem_e_detectado():
    assert vc.dados_colados_no_importador("dados_brutos = '''\nlinha\n'''\n") is True


# ---------------------------------------------------------------------------
# Regra 3: credenciais reais
# ---------------------------------------------------------------------------
# As URLs de exemplo são montadas em duas partes de propósito: escritas por extenso,
# a própria verificação (hook e CI) bloquearia este arquivo de teste.
URL_REAL_1 = "DATABASE_URL=postgresql" + "://admin:Sup3rS3gredo@localhost:5432/banco"
URL_REAL_2 = 'url = "postgres' + '://joao:minhaSenhaReal@db.exemplo.com/app"'


@pytest.mark.parametrize("linha", [
    URL_REAL_1,
    URL_REAL_2,
    "SECRET_KEY=8f3a9c1d2b7e4f60a1b2c3d4e5f60718",
    "export SECRET_KEY='abcdef1234567890'",
])
def test_credenciais_reais_sao_detectadas(linha):
    assert vc.credenciais_no_texto(linha)


@pytest.mark.parametrize("linha", [
    "DATABASE_URL=postgresql://usuario:senha@localhost:5432/controle_financeiro",
    "# postgresql://USUARIO:SENHA@HOST:PORTA/NOME_DO_BANCO",
    "DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@localhost/db",
    "SECRET_KEY=troque-por-um-texto-longo-e-aleatorio",
    "SECRET_KEY=sua-chave-aqui",
    "app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')",
    '"(ex.: SECRET_KEY=um-texto-longo) antes de iniciar o app."',
    "DATABASE_URL=sqlite://",
    "monkeypatch.delenv('SECRET_KEY', raising=False)",
])
def test_exemplos_e_codigo_normal_nao_sao_falsos_positivos(linha):
    assert vc.credenciais_no_texto(linha) == []


def test_mensagem_de_erro_nao_vaza_o_segredo():
    problemas = vc.verificar_arquivo("x.py", b"SECRET_KEY=8f3a9c1d2b7e4f60a1b2c3d4e5f60718\n")

    assert problemas
    assert not any("8f3a9c1d" in p for p in problemas)


def test_arquivo_binario_so_vale_pelo_nome():
    assert vc.verificar_arquivo("logo.png", b"\x89PNG\x00SECRET_KEY=8f3a9c1d2b7e4f60") == []
    assert vc.verificar_arquivo("dados.db", b"\x00\x01\x02")  # nome proibido


# ---------------------------------------------------------------------------
# Uso real contra um repositório Git temporário
# ---------------------------------------------------------------------------
@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True)

    git("init", "-q")
    git("config", "user.email", "t@t.com")
    git("config", "user.name", "Teste")
    (tmp_path / "tools").mkdir()
    git.pasta = tmp_path
    return git


def _rodar(repo, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo.pasta, capture_output=True, text=True)


def _escrever(repo, caminho, conteudo):
    destino = repo.pasta / caminho
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(conteudo, encoding="utf-8")
    repo("add", caminho)


def test_commit_normal_passa(repo):
    _escrever(repo, "app.py", "print('oi')\n")

    assert _rodar(repo).returncode == 0


def test_env_no_staging_bloqueia(repo):
    _escrever(repo, ".env", "SECRET_KEY=abc\n")

    resultado = _rodar(repo)

    assert resultado.returncode == 1
    assert ".env" in resultado.stdout and "BLOQUEADO" in resultado.stdout


def test_env_example_passa(repo):
    _escrever(repo, ".env.example", "SECRET_KEY=troque-por-um-texto-longo\nDATABASE_URL=postgresql://usuario:senha@localhost/db\n")

    assert _rodar(repo).returncode == 0


def test_importador_com_dados_bloqueia_e_limpo_passa(repo):
    _escrever(repo, "tools/importar_excel.py", 'dados_brutos = """\n25/nov\tMercado\tLazer\tNubank\t R$ 2,72\n"""\n')
    assert _rodar(repo).returncode == 1

    _escrever(repo, "tools/importar_excel.py", 'dados_brutos = """\n"""\n')
    assert _rodar(repo).returncode == 0


def test_apagar_arquivo_proibido_nao_bloqueia(repo):
    """Quem está REMOVENDO um .env do repositório não pode ser impedido."""
    _escrever(repo, "backup.sql", "x")
    repo("-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")  # entra sem verificação
    repo("rm", "-q", "backup.sql")

    assert _rodar(repo).returncode == 0


def test_modo_tudo_olha_arquivos_ja_versionados(repo):
    _escrever(repo, "tools/importar_excel.py", 'dados_brutos = """\ndado\n"""\n')
    repo("commit", "-q", "-m", "x")

    assert _rodar(repo).returncode == 0           # nada no staging
    assert _rodar(repo, "--tudo").returncode == 1  # mas o repositório tem o problema
