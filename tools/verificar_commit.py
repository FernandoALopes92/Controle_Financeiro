"""Verificação de segurança ANTES do commit (e no CI).

Bloqueia o commit se ele incluir:
  1. arquivos de segredo ou de dados:  .env, *.sql, *.dump, *.bak, *.db, *.sqlite3
     (o modelo .env.example é permitido);
  2. dados colados no tools/importar_excel.py (o bloco dados_brutos deve ficar vazio);
  3. senha de banco ou SECRET_KEY de verdade escritas em qualquer arquivo
     (valores de exemplo como "usuario:senha" ou "troque-por-..." são aceitos).

Como usar:
  - Automático: ligue o hook uma vez por clone do repositório:
        git config core.hooksPath .githooks
    e a verificação roda sozinha a cada "git commit".
  - Manual, nos arquivos que estão no staging:   python tools/verificar_commit.py
  - Manual, em todos os arquivos versionados:    python tools/verificar_commit.py --tudo
    (é o que o GitHub Actions roda, como segunda barreira)

Se o aviso for um falso positivo e você tiver certeza, dá para ignorar uma vez com
"git commit --no-verify" (o CI ainda vai avisar).

O script nunca imprime o valor do segredo encontrado: mostra só o arquivo, a linha e o motivo.
"""
import os
import re
import subprocess
import sys

TAMANHO_MAXIMO_TEXTO = 1_000_000  # arquivos maiores que 1 MB são tratados como binários

EXTENSOES_PROIBIDAS = {".sql", ".dump", ".bak", ".sqlite", ".sqlite3", ".db"}

# Valores de EXEMPLO aceitos (não são segredos de verdade). A comparação é exata ou
# por início de texto, nunca "contém": uma senha real como "minhaSenhaReal" tem de ser pega.
EXEMPLOS_EXATOS = {
    "senha", "password", "pass", "passwd", "segredo", "secret", "changeme",
    "suasenha", "sua_senha", "sua-senha", "xxx", "xxxx", "xxxxx", "****", "*****",
}
PREFIXOS_DE_EXEMPLO = (
    "troque", "sua-", "sua_", "your", "change", "exemplo", "example",
    "<", "$", "{", "%", "...", "xxx",
)

RE_URL_COM_SENHA = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis)://([^:/\s'\"@]+):([^@\s'\"]+)@",
    re.IGNORECASE,
)
RE_SECRET_KEY = re.compile(r"^\s*(?:export\s+)?SECRET_KEY\s*=\s*['\"]?([^\s'\"#]+)", re.IGNORECASE)
RE_DADOS_BRUTOS = re.compile(r'dados_brutos\s*=\s*("""|\'\'\')(.*?)\1', re.DOTALL)


def _normalizar(caminho: str) -> str:
    return caminho.replace("\\", "/")


def caminho_proibido(caminho: str):
    """Motivo pelo qual o ARQUIVO não pode ser versionado, ou None se pode."""
    nome = os.path.basename(_normalizar(caminho)).lower()

    if nome == ".env" or (nome.startswith(".env.") and nome != ".env.example"):
        return "arquivo de segredos (.env): fica só no seu computador"

    extensao = os.path.splitext(nome)[1]
    if extensao in EXTENSOES_PROIBIDAS:
        return f"arquivo de banco/backup ({extensao}): pode conter dados financeiros reais"

    return None


def dados_colados_no_importador(conteudo: str) -> bool:
    """True se o bloco dados_brutos do importar_excel.py tem alguma linha dentro."""
    achado = RE_DADOS_BRUTOS.search(conteudo)
    return bool(achado and achado.group(2).strip())


def _eh_exemplo(valor: str) -> bool:
    valor = valor.lower()
    return valor in EXEMPLOS_EXATOS or valor.startswith(PREFIXOS_DE_EXEMPLO)


def credenciais_no_texto(conteudo: str):
    """Lista de (número_da_linha, motivo) para senha de banco/SECRET_KEY reais."""
    problemas = []
    for numero, linha in enumerate(conteudo.splitlines(), start=1):
        url = RE_URL_COM_SENHA.search(linha)
        if url and not _eh_exemplo(url.group(2)):
            problemas.append((numero, "URL de banco com senha escrita no arquivo"))
        chave = RE_SECRET_KEY.match(linha)
        if chave and not _eh_exemplo(chave.group(1)):
            problemas.append((numero, "SECRET_KEY com valor real escrita no arquivo"))
    return problemas


def verificar_arquivo(caminho: str, conteudo):
    """Todos os problemas de um arquivo. `conteudo` é bytes (ou None se não puder ser lido)."""
    problemas = []

    motivo = caminho_proibido(caminho)
    if motivo:
        problemas.append(motivo)

    if conteudo is None or b"\x00" in conteudo[:8000] or len(conteudo) > TAMANHO_MAXIMO_TEXTO:
        return problemas  # binário ou grande demais: só vale a regra do nome

    texto = conteudo.decode("utf-8", errors="ignore")

    if _normalizar(caminho).endswith("tools/importar_excel.py") and dados_colados_no_importador(texto):
        problemas.append(
            "dados colados em dados_brutos: apague as linhas do importar_excel.py antes de commitar"
        )

    for numero, motivo in credenciais_no_texto(texto):
        problemas.append(f"linha {numero}: {motivo}")

    return problemas


# ---------------------------------------------------------------------------
# Leitura do git
# ---------------------------------------------------------------------------
def _git(*argumentos) -> bytes:
    return subprocess.run(["git", *argumentos], check=True, capture_output=True).stdout


def _lista(saida: bytes):
    return [item.decode("utf-8", errors="replace") for item in saida.split(b"\0") if item]


def arquivos_no_staging():
    # ACMR = adicionados, copiados, modificados e renomeados (apagar um arquivo nunca bloqueia)
    return _lista(_git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"))


def ler_do_staging(caminho: str):
    try:
        return _git("show", f":{caminho}")
    except subprocess.CalledProcessError:
        return None


def arquivos_versionados():
    return _lista(_git("ls-files", "-z"))


def ler_do_disco(caminho: str):
    try:
        with open(caminho, "rb") as arquivo:
            return arquivo.read()
    except OSError:
        return None


def main(argumentos) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # consoles antigos do Windows não quebram

    tudo = "--tudo" in argumentos
    arquivos = arquivos_versionados() if tudo else arquivos_no_staging()
    ler = ler_do_disco if tudo else ler_do_staging

    encontrados = {}
    for caminho in arquivos:
        problemas = verificar_arquivo(caminho, ler(caminho))
        if problemas:
            encontrados[caminho] = problemas

    if not encontrados:
        return 0

    print("\nCOMMIT BLOQUEADO: encontrei coisas que não devem ir para o Git:\n" if not tudo
          else "\nVERIFICAÇÃO FALHOU: há coisas que não devem estar no repositório:\n")
    for caminho, problemas in encontrados.items():
        print(f"  {caminho}")
        for problema in problemas:
            print(f"      - {problema}")
    if tudo:
        print("\nCorrija os arquivos acima e faça um novo commit.\n")
    else:
        print(
            "\nComo resolver:\n"
            "  - tire o arquivo do commit:   git restore --staged <arquivo>\n"
            "  - ou limpe o conteúdo, rode git add de novo e repita o commit;\n"
            "  - se for um falso positivo e você tem certeza:   git commit --no-verify\n"
        )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
