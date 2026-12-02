# Ferramentas auxiliares

Scripts de desenvolvimento e manutenção. Eles **não fazem parte do app em produção**.

Rode sempre da **raiz do projeto**, com o `.venv` ativo e o `.env` configurado:

```bash
python tools/NOME_DO_SCRIPT.py
```

> ⚠️ Os scripts que gravam no banco usam o `DATABASE_URL` do seu `.env`.
> Antes de rodar qualquer um deles contra o banco oficial, faça um backup.

| Script                      | O que faz                                                                                          | Grava no banco? |
| --------------------------- | -------------------------------------------------------------------------------------------------- | --------------- |
| `checar_templates.py`       | Confere se todos os templates Jinja têm sintaxe válida (use depois de editar HTML).                | Não             |
| `conferir_saldos.py`        | Recalcula o saldo de cada conta do zero e compara com o saldo guardado. Somente leitura.           | Não             |
| `corrigir_grupos.py`        | Preenche o grupo das compras de cartão sem grupo (para "alterar esta e as próximas" funcionar).    | Só com `--aplicar` |
| `criar_banco.py`            | Cria as tabelas pelo SQLAlchemy (`db.create_all()`). Para um banco novo; o dia a dia usa migrations. | Sim          |
| `importar_excel.py`         | Importa compras de cartão coladas da planilha (veja o cabeçalho do arquivo).                       | Sim             |
| `limpar_banco.py`           | **Apaga todas as movimentações de cartão e todas as faturas.** Pede confirmação digitando `APAGAR`. | Sim (destrutivo) |
| `verificar_commit.py`       | Bloqueia commit com `.env`, `.sql`/`.dump`/`.db`, dados colados no importador ou senhas reais. Roda sozinho pelo hook (veja abaixo) e no CI. | Não |
| `gerar_parcelas_futuras.py` | **OBSOLETO — não use.** Quebrou na refatoração para services e tem dados fixos de jul/2026.        | —               |

## Cuidados

- `importar_excel.py` guarda as linhas coladas **dentro do próprio arquivo**: depois de importar, apague
  as linhas (senão rodar de novo duplica tudo) e **não faça commit de dados financeiros reais**.
- `gerar_parcelas_futuras.py` pode ser apagado do repositório sem prejuízo.

## Verificação automática antes do commit

O hook `.githooks/pre-commit` roda o `verificar_commit.py` a cada `git commit` e **recusa o commit**
se ele incluir `.env`, backups de banco (`.sql`, `.dump`, `.bak`, `.db`), dados colados no
`importar_excel.py` ou uma senha/`SECRET_KEY` de verdade. O modelo `.env.example` é permitido.

Ligue uma vez por clone do repositório:

```bash
git config core.hooksPath .githooks
```

Se a verificação bloquear, ela mostra o arquivo e o motivo (nunca o valor do segredo). Para resolver:
`git restore --staged <arquivo>`, ou limpe o conteúdo e repita o commit. Em caso de falso positivo,
`git commit --no-verify` pula a verificação uma vez. O GitHub Actions roda a mesma checagem em todos os
arquivos do repositório (`python tools/verificar_commit.py --tudo`), como segunda barreira.
