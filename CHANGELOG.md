# Changelog

Todas as mudanças relevantes deste projeto serão documentadas neste arquivo.

O versionamento do projeto passou a ser controlado por Git a partir desta versão.

---

## [1.1.0] - 2026-11-27

Do snapshot de julho até aqui: redesign completo da interface, camada de services,
testes automatizados, regras novas de fatura de cartão e um pacote de segurança.

### Adicionado

- **Cartão e faturas:** parcelas guardam a data original da compra; fatura fechada fica imutável
  (compras bloqueadas para editar/excluir); deslocamento de faturas; grupos de parcelas e de
  recorrentes, com "alterar esta e as próximas" (só aparece quando há próximas).
- **Tag "Com atraso"** nas faturas pagas depois do vencimento (calculada pelas datas dos pagamentos,
  sem coluna nova) e monitor de faturas do dashboard com **atuais e próximas**.
- **Pagar fatura:** a data de pagamento abre com o vencimento e avisa se for posterior a ele.
- **Contas:** exclusão definitiva de conta sem nenhum uso (mesmo com saldo inicial) e **reativação**
  de contas inativas.
- **Categorias:** campo de **pesquisa** (ignora acentos e maiúsculas), lista de desativadas e
  **reativação**.
- **Recorrência de 6 meses e 1 ano** (além de 3 meses) em contas e cartão.
- Transferências abrem com a data de hoje; alertas de transferência (mesma conta, valor, saldo).
- Scripts em `tools/`: `conferir_saldos.py` (somente leitura), `corrigir_grupos.py`, `checar_templates.py`.
- `requirements-dev.txt`, `.env.example` e documentação das ferramentas.
- **Verificação antes do commit** (`tools/verificar_commit.py` + hook em `.githooks/`): bloqueia `.env`,
  backups de banco, dados colados no `importar_excel.py` e senhas/`SECRET_KEY` reais. O GitHub Actions
  roda a mesma checagem em todo o repositório.

### Alterado

- Redesign completo da interface: Design System, sidebar, dashboard, supermodal, modais e
  confirmações padronizados, relatórios, identidade visual e logos de cartões e contas.
- Regras de negócio extraídas das rotas para `app/services/` (conta, categoria, cartão, fatura,
  movimentação, transferência), cobertas por testes.
- Listas ordenadas: faturas por vencimento e saldos das contas do maior para o menor.
- Mensagens mais claras: categoria "desativada" (não "excluída"); modal de excluir conta explica
  o que acontece.
- `requirements.txt` enxuto (só dependências diretas, em UTF-8); testes em `requirements-dev.txt`.
- O workflow do GitHub Actions instala `requirements-dev.txt` e mostra a cobertura.

### Corrigido

- Valor digitado com ponto (ex.: `21.28`) virava número gigante ao atualizar compra do cartão.
- Filtro de categorias do cartão zerava a tabela (lia a coluna errada).
- A nova compra do cartão listava categorias de **outras famílias**.
- Categoria desativada continuava aparecendo nos formulários de novos lançamentos.
- Conta que só tinha transferências ou pagamentos de fatura podia ser apagada e quebrar o banco.
- `?ano=abc` / `?mes=99` na tela do cartão davam erro 500.
- Transferências quebravam quando o navegador não enviava o `Referer`.
- Nome de logo só com acentos/ideogramas era salvo sem extensão.

### Segurança

- Limite de tentativas de login (5 por e-mail+IP e 20 por IP em 15 minutos).
- Logout por `POST` com token CSRF.
- Cookies de sessão `HttpOnly` e `SameSite=Lax` (`Secure` com `SESSION_COOKIE_SECURE=1`).
- `SECRET_KEY` obrigatória: o app não inicia sem ela.
- Cabeçalhos `X-Content-Type-Options`, `X-Frame-Options` e `Referrer-Policy`; SVGs servidos com
  política que bloqueia script.
- Upload de logo: confere o conteúdo (PNG/JPEG/WEBP), recusa SVG com código e limita o tamanho
  (2 MB por logo, 4 MB por requisição).
- Valores monetários: `NaN`, `Infinity`, mais de 2 casas decimais e valores acima de
  R$ 99.999.999,99 são recusados; movimentações com valor zero ou negativo também.
- Erros inesperados vão para o log, sem expor a exceção na tela.
- `tools/limpar_banco.py` passou a exigir confirmação.

### Testes

- De dezenas para **247 testes**; cobertura de ~54% para ~70%.
- Novos testes de rota (isolamento entre famílias, reativação, monitor, pesquisa) e de segurança.
- A suíte roda sem `.env` (chave de teste no `conftest.py`), como no GitHub Actions.

### Removido

- `config.py` (não era usado) e a cópia antiga `cartao_service copy.py`.

---

## [1.0.0] - 2026-07-29

### Adicionado

- Inicialização do controle de versão com Git.
- Criação da documentação principal (`README.md`).
- Organização da documentação técnica do projeto.
- Definição do `.gitignore`.
- Inclusão do projeto no versionamento.

### Estado atual do projeto

#### Backend

- Sistema desenvolvido em Flask.
- Banco de dados PostgreSQL.
- Estrutura de rotas consolidada.
- Sistema funcional.

#### Frontend

- Dashboard financeiro.
- Controle de movimentações.
- Cartões de crédito.
- Contas.
- Categorias.
- Meios de pagamento.
- Relatórios.

#### Documentação

- README
- VISION
- ROADMAP
- DESIGN_SYSTEM
- Guia de estilo

### Observações

Esta versão representa o primeiro snapshot oficial do projeto dentro do Git.

O sistema encontra-se funcional e, paralelamente, passa por um processo de redesign completo da interface, preservando integralmente a lógica de negócio.
