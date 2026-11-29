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
- [ ] Mais testes de rota (relatórios, movimentações, meios de pagamento)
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

## Performance

- [ ] Revisão SQLAlchemy
- [ ] Otimização CSS
- [ ] Otimização JavaScript

---

## Deploy

- [ ] Docker
- [ ] GitHub
- [ ] Produção
