import os
from decimal import Decimal

from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash
from app.models import db, MeioPagamento, Fatura, MovimentacaoCartao
from app.utils.db_utils import get_meios_pagamento
from app.utils.upload_utils import salvar_logo, LogoInvalidoError
from app.utils.valores import converter_valor_para_decimal
from flask_login import login_required, current_user

meios_pagamento_bp = Blueprint("meios_pagamento", __name__, url_prefix="/meios_pagamento")


def _pasta_logos() -> str:
    """Pasta das logos dos cartões (caminho absoluto; os testes trocam pela chave UPLOAD_LOGOS_CARTOES)."""
    return current_app.config.get("UPLOAD_LOGOS_CARTOES") or os.path.join(
        current_app.root_path, "static", "logos", "cartoes"
    )


def _ler_dados(form):
    """Valida o formulário de cartão. Devolve (dados, None) ou (None, mensagem_de_erro).

    Antes o fechamento/vencimento aceitavam qualquer número (0, 40, -5...). Um dia 40
    gravado no cartão fazia toda compra nele estourar erro 500 ao calcular a fatura;
    e o limite aceitava "nan" e valores negativos.
    """
    nome = (form.get("nome") or "").strip()
    tipo = (form.get("tipo") or "").strip()
    if not nome or not tipo:
        return None, "Nome e tipo do meio de pagamento são obrigatórios."

    limite_texto = (form.get("limite") or "").strip()
    limite = Decimal("0") if not limite_texto else converter_valor_para_decimal(limite_texto)
    if limite is None or limite < 0:
        return None, "Limite inválido. Use um número maior ou igual a zero (ex.: 5.000,00)."

    try:
        fechamento_dia = int(form.get("fechamento_dia"))
        vencimento_dia = int(form.get("vencimento_dia"))
    except (TypeError, ValueError):
        return None, "Fechamento e vencimento devem ser dias numéricos entre 1 e 31."
    if not (1 <= fechamento_dia <= 31) or not (1 <= vencimento_dia <= 31):
        return None, "Fechamento e vencimento devem ser dias entre 1 e 31."

    return {
        "nome": nome, "tipo": tipo, "limite": limite,
        "fechamento_dia": fechamento_dia, "vencimento_dia": vencimento_dia,
    }, None


# Rota para listar os meios de pagamento
@meios_pagamento_bp.route("/", methods=["GET", "POST"])
@login_required
def listar():
    if request.method == "POST":
        dados, erro = _ler_dados(request.form)
        if erro:
            flash(erro, "danger")
            return redirect(url_for("meios_pagamento.listar"))

        try:
            logo_filename = salvar_logo(request.files.get("logo"), _pasta_logos())
        except LogoInvalidoError as e:
            flash(str(e), "danger")
            return redirect(url_for("meios_pagamento.listar"))

        novo_meio_pagamento = MeioPagamento(
            **dados,
            usuario_id=current_user.id,
            familia_id=current_user.familia_id,
            logo=logo_filename
        )
        db.session.add(novo_meio_pagamento)
        db.session.commit()
        flash("Meio de pagamento criado com sucesso!", "success")
        return redirect(url_for("meios_pagamento.listar"))

    meios_pagamento = get_meios_pagamento()
    return render_template("/navbar/meios_pagamento.html", meios_pagamento=meios_pagamento)


# Rota para editar um meio de pagamento
@meios_pagamento_bp.route("/editar/<int:id>", methods=["GET", "POST"])
@login_required
def editar_meio_pagamento(id):
    meio_pagamento = MeioPagamento.query.filter_by(
        id=id, familia_id=current_user.familia_id
    ).first_or_404()

    if request.method == "POST":
        dados, erro = _ler_dados(request.form)
        if erro:
            flash(erro, "danger")
            return redirect(url_for("meios_pagamento.listar"))

        try:
            logo_filename = salvar_logo(request.files.get("logo"), _pasta_logos())
        except LogoInvalidoError as e:
            flash(str(e), "danger")
            return redirect(url_for("meios_pagamento.listar"))

        # Só aplica depois de TUDO validado: um erro nunca deixa o cartão pela metade.
        for campo, valor in dados.items():
            setattr(meio_pagamento, campo, valor)
        if logo_filename:
            meio_pagamento.logo = logo_filename

        db.session.commit()
        flash("Meio de pagamento atualizado com sucesso!", "success")
        return redirect(url_for("meios_pagamento.listar"))

    # GET: a edição é feita pelo modal da lista (o template editar_meio_pagamento.html
    # não existe mais; abri-lo dava erro 500).
    return redirect(url_for("meios_pagamento.listar"))


# Rota para excluir um meio de pagamento
@meios_pagamento_bp.route("/excluir/<int:id>", methods=["POST"])
@login_required
def excluir_meio_pagamento(id):
    meio_pagamento = MeioPagamento.query.filter_by(
        id=id, familia_id=current_user.familia_id
    ).first_or_404()

    # Cartão com compras ou faturas não pode ser apagado: o banco recusa (erro 500) ou,
    # pior, o histórico financeiro se perderia. Sem histórico, pode excluir.
    tem_historico = (
        MovimentacaoCartao.query.filter_by(cartao_id=meio_pagamento.id).first()
        or Fatura.query.filter_by(cartao_id=meio_pagamento.id).first()
    )
    if tem_historico:
        flash(
            "Este cartão tem histórico de compras ou faturas e não pode ser excluído, "
            "para não perder seus registros.",
            "warning",
        )
        return redirect(url_for("meios_pagamento.listar"))

    db.session.delete(meio_pagamento)
    db.session.commit()
    flash("Meio de pagamento excluído com sucesso!", "success")
    return redirect(url_for("meios_pagamento.listar"))
