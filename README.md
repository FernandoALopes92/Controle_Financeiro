# 💰 Controle Financeiro

![Status](https://img.shields.io/badge/status-em%20desenvolvimento-yellow)
![Python](https://img.shields.io/badge/Python-3.x-blue)
![Flask](https://img.shields.io/badge/Flask-Framework-black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-blue)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-purple)

Sistema web para gerenciamento financeiro pessoal desenvolvido em **Python + Flask + PostgreSQL**, com foco em organização financeira, controle de despesas, receitas e cartões de crédito.

> **Status do projeto:** 🚧 Em evolução — atualmente passando por um processo de redesign completo da interface mantendo 100% da lógica de negócio existente.

---

## 📑 Índice

- [Visão Geral](#-visão-geral)
- [Tecnologias](#-tecnologias)
- [Estrutura do Projeto](#-estrutura-do-projeto)
- [Como Executar](#-como-executar)
- [Documentação](#-documentação)
- [Redesign da Interface](#-redesign-da-interface)
- [Princípios do Projeto](#-princípios-do-projeto)
- [Versionamento](#-versionamento)
- [Próximos Passos](#-próximos-passos)

---

# 📸 Visão Geral

O sistema permite acompanhar a situação financeira através de um dashboard intuitivo e gerenciar todas as movimentações financeiras em um único lugar.

## Objetivo

O objetivo do **Controle Financeiro** é fornecer uma plataforma simples e intuitiva para gerenciamento financeiro pessoal, permitindo acompanhar receitas, despesas, cartões de crédito e indicadores financeiros de forma organizada.

Além do uso pessoal, o projeto também serve como ambiente de estudo e evolução em desenvolvimento web utilizando Flask e PostgreSQL.

## Funcionalidades

- 📊 Dashboard Financeiro
- 💵 Controle de Receitas e Despesas
- 💳 Cartões de Crédito
- 🧾 Controle de Faturas
- 🏦 Contas Bancárias
- 🏷 Categorias
- 💰 Meios de Pagamento
- 📈 Relatórios
- 🔄 Transferências entre Contas

---

# 🛠 Tecnologias

## Backend

- Python
- Flask
- SQLAlchemy
- PostgreSQL

## Frontend

- HTML5
- CSS3
- Bootstrap
- JavaScript

---

# 🏗 Arquitetura

O projeto segue uma arquitetura baseada em Flask, separando responsabilidades entre:

- Models
- Rotas
- Templates
- Arquivos estáticos
- Serviços
- Utilitários

Essa organização facilita manutenção, testes e evolução do sistema.

# 📁 Estrutura do Projeto

```
Controle_Financeiro/
│
├── app/
│   ├── routes/
│   ├── services/
│   ├── static/
│   ├── templates/
│   └── utils/
│
├── docs/
├── migrations/
├── tests/
├── tools/
│
├── run.py
├── requirements.txt          # dependências de produção
├── requirements-dev.txt      # + ferramentas de teste
├── .env.example              # modelo das variáveis de ambiente
├── CHANGELOG.md
└── README.md
```

---

# 🚀 Como executar

## 1. Clonar o projeto

```bash
git clone <repositorio>
```

## 2. Criar ambiente virtual

Windows

```bash
python -m venv .venv
```

Ativar

```bash
.venv\Scripts\activate
```

## 3. Instalar dependências

```bash
pip install -r requirements-dev.txt
```

> Para rodar só o app (sem testes), `pip install -r requirements.txt` basta.

## 4. Configurar as variáveis de ambiente

Copie o modelo e preencha os valores:

```bash
copy .env.example .env      # Windows (no Linux/macOS: cp .env.example .env)
```

| Variável                | Para que serve                                                         |
| ----------------------- | ---------------------------------------------------------------------- |
| `SECRET_KEY`            | Chave das sessões e do CSRF. **Obrigatória** (o app não inicia sem ela). |
| `DATABASE_URL`          | Conexão com o PostgreSQL.                                              |
| `FLASK_DEBUG`           | `True` só em desenvolvimento local.                                    |
| `SESSION_COOKIE_SECURE` | `1` quando publicado com HTTPS; `0` em `http://localhost`.              |

O arquivo `.env` guarda segredos e **nunca deve ir para o Git** (já está no `.gitignore`).

## 5. Criar/atualizar o banco

```bash
flask --app run db upgrade
```

## 6. Executar

```bash
python run.py
```

## 7. Ativar a proteção contra commits perigosos (uma vez por clone)

```bash
git config core.hooksPath .githooks
```

A partir daí, todo `git commit` é verificado e **bloqueado** se incluir `.env`, backup de banco
(`.sql`, `.dump`, `.db`), dados colados no `tools/importar_excel.py` ou senhas reais.
Detalhes em `tools/README.md`.

## 8. Rodar os testes

```bash
pytest                                      # todos os testes
pytest --cov=app --cov-report=term-missing  # com cobertura
```

Os testes usam um banco em memória: **não tocam no seu banco real** e não precisam de `.env`.

---

# 📚 Documentação

Toda a documentação técnica do projeto está localizada na pasta `docs/`.

Este projeto possui documentação complementar:

| Arquivo                 | Descrição                     |
| ----------------------- | ----------------------------- |
| `docs/VISION.md`        | Objetivos do sistema          |
| `docs/ROADMAP.md`       | Evolução planejada            |
| `docs/DESIGN_SYSTEM.md` | Documentação do Design System |
| `docs/STYLE_GUIDE.md`   | Guia de estilo                |
| `CHANGELOG.md`          | Histórico de mudanças         |
| `tools/README.md`       | Scripts de manutenção         |

---

# 🎨 Redesign da Interface

O frontend está sendo modernizado com os seguintes objetivos:

- Design System reutilizável
- Layout responsivo
- Melhor experiência do usuário
- Acessibilidade
- Componentização
- Preservação total da lógica de negócio

Até o momento foram concluídas:

- ✅ Arquitetura CSS
- ✅ Layout Base
- ✅ Sidebar
- ✅ Topbar
- ✅ Dashboard
- ✅ Telas principais
- 🚧 Telas auxiliares em andamento

---

# 🔒 Princípios do Projeto

Princípios que guiam as mudanças:

- Regras de negócio ficam em `app/services/` e são cobertas por testes.
- Toda consulta é filtrada pela família do usuário logado.
- Mudanças no banco só por migrations.
- O banco de dados permanece compatível entre versões.

---

# 📝 Versionamento

O projeto utiliza **Git** para controle de versão.

Fluxo adotado:

```
main
 │
 ├── Commits estáveis
 │
 └── Branches de desenvolvimento
```

---

# 📌 Próximos Passos

Veja o `docs/ROADMAP.md` para a lista completa. Em destaque:

- Fatura fechada/paga: lançar a compra na próxima fatura automaticamente
- Limpeza do CSS e revisão de responsividade
- Mais testes de rota

---

# 🤝 Contribuição

Este projeto está em desenvolvimento contínuo.

Sugestões e melhorias são bem-vindas através de Issues ou Pull Requests.

---

# 👨‍💻 Autor

Projeto desenvolvido e mantido por **Fernando Lopes**.
