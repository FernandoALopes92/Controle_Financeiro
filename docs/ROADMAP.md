# Gestão Financeira

Sistema desenvolvido em Python + Flask + PostgreSQL para controle financeiro familiar.

---

# Objetivos

- Simplicidade
- Facilidade de uso
- Rapidez
- Interface agradável
- Controle financeiro completo

---

# Roadmap 2.0

## Arquitetura

- [x] Factory Pattern
- [x] Blueprints
- [x] PostgreSQL
- [x] Flask-Migrate
- [x] Camada de services (regras de negócio fora das rotas)
- [x] Testes automatizados + CI no GitHub Actions
- [x] Testes de rota (cobertura de ~95%; toda rota exige login; isolamento entre famílias)
- [ ] Mover as consultas pesadas de `movimentacoes.py` e `dashboard.py` para services

---

## UI

- [x] Novo Design System
- [ ] Padronização dos Cards
- [ ] Nova Tipografia
- [ ] Tabelas Modernizadas
- [ ] Componentes Reutilizáveis

---

## UX

- [ ] Melhor Feedback Visual
- [ ] Loading elegante
- [ ] Skeleton
- [ ] Toasts padronizados

---

## Segurança

- [x] Isolamento por família nas consultas (com testes)
- [x] CSRF em todos os formulários
- [x] Limite de tentativas de login
- [x] Logout por POST, cookies `HttpOnly`/`SameSite`, `SECRET_KEY` obrigatória
- [x] Validação de upload de logos e de valores monetários
- [x] Verificação antes do commit (bloqueia `.env`, backups de banco, dados e senhas reais)
- [ ] HTTPS + `SESSION_COOKIE_SECURE=1` e `ProxyFix` (quando publicar)
- [ ] Content-Security-Policy (exige remover scripts/estilos inline)

---

## Pendências do dia a dia

- [ ] Fatura fechada/paga: lançar a compra automaticamente na próxima fatura
- [ ] Ferramenta para adicionar lançamentos em lote
- [ ] Mais efeitos/animações no dashboard
- [ ] Padronizar os modais restantes (pagar fatura, excluir)
- [ ] Limpeza do CSS (regras duplicadas, `!important`)
- [ ] Revisar a responsividade (mov_contas e dashboard)

---

## Ideias para avaliar

- [ ] **Confirmar/ajustar as datas de uma fatura** (ícone ou lápis no card da fatura → modal com
  fechamento e vencimento e botão "Confirmar", com um "datas confirmadas" depois).
  - Etapa 1: só o **vencimento** (afeta a exibição, a ordenação e a tag "Com atraso"; nenhuma compra muda de fatura).
  - Etapa 2: o **fechamento**, só em faturas abertas. É a parte delicada: ele decide em qual fatura cada compra
    cai, então exige reatribuir compras entre faturas respeitando fatura fechada/paga e parcelas já projetadas.
  - As faturas já guardam as duas datas; no máximo uma coluna `datas_confirmadas`.
  - Antes de decidir: anotar os casos em que a data do app difere da do banco (cartão, mês, data real).
    Se for sempre o mesmo cartão, avaliar uma opção por cartão ("fecha N dias antes do vencimento").
- [ ] Definir a regra para pagamento **maior que o saldo** da fatura (hoje debita da conta o valor inteiro digitado).
- [ ] Fatura fechada/paga: lançar a compra automaticamente na próxima fatura.

---

## Manutenção

- [x] Trocar `Query.get_or_404()` pelo padrão novo do SQLAlchemy 2.0 (`db.get_or_404`); a suíte roda sem avisos.

---

## Performance

- [ ] Revisão SQLAlchemy
- [ ] Otimização CSS
- [ ] Otimização JavaScript

---

## Deploy

- [ ] Docker
- [ ] GitHub
- [ ] Produção
