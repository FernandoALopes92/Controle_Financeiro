import os
from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash
from app.models import db, Conta
from flask_login import login_required, current_user
from app.utils.db_utils import get_contas
from app.utils.upload_utils import salvar_logo, LogoInvalidoError
from app.utils.valores import converter_valor_para_decimal
from app.services import conta_service

contas_bp = Blueprint("contas", __name__, url_prefix="/contas")


def _pasta_logos() -> str:
    """Pasta das logos das contas. Caminho absoluto (a partir da pasta do app), para
    funcionar mesmo se o servidor for iniciado de outro diretório. Os testes trocam
    a pasta pela chave UPLOAD_LOGOS_CONTAS."""
    return current_app.config.get("UPLOAD_LOGOS_CONTAS") or os.path.join(
        current_app.root_path, "static", "logos", "contas"
    )


def _ler_saldo(texto):
    """Saldo inicial digitado ("1.234,56", "-50", vazio = 0). None se for inválido."""
    texto = (texto or "").strip()
    if not texto:
        return Decimal("0")
    return converter_valor_para_decimal(texto)  # recusa nan/inf, 3+ casas e valores absurdos


def _ler_data(texto):
    """(data, erro). Texto vazio devolve (None, None): quem chama decide o padrão."""
    texto = (texto or "").strip()
    if not texto:
        return None, None
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date(), None
    except ValueError:
        return None, "Data inválida."

@contas_bp.route("/", methods=["GET", "POST"])
@login_required
def listar():
    if request.method == "POST":
        nome = (request.form.get("nome") or "").strip()
        tipo = (request.form.get("tipo") or "").strip()
        logo_file = request.files.get("logo")

        if not nome or not tipo:
            flash("Nome e tipo da conta são obrigatórios.", "danger")
            return redirect(url_for("contas.listar"))

        data_formatada, erro_data = _ler_data(request.form.get("data"))
        if erro_data:
            flash(erro_data, "danger")
            return redirect(url_for("contas.listar"))

        saldo = _ler_saldo(request.form.get("saldo_inicial"))
        if saldo is None:
            flash("Saldo inicial inválido. Use um número com ponto ou vírgula (ex.: 1.234,56).", "danger")
            return redirect(url_for("contas.listar"))

        try:
            logo_filename = salvar_logo(logo_file, _pasta_logos())
        except LogoInvalidoError as e:
            flash(str(e), "danger")
            return redirect(url_for("contas.listar"))

        nova_conta = Conta(
            nome=nome, data=data_formatada or date.today(),  # a coluna data é obrigatória
            saldo_inicial=saldo, saldo_atual=saldo,
            tipo=tipo, usuario_id=current_user.id, familia_id=current_user.familia_id,
            logo=logo_filename
        )
        db.session.add(nova_conta)
        db.session.commit()
        flash("Conta adicionada com sucesso!", "success")
        return redirect(url_for("contas.listar"))

    contas = get_contas(incluir_inativas=True)
    return render_template("navbar/contas.html", contas=contas)


@contas_bp.route("/editar/<int:id>", methods=["POST"])
@login_required
def editar_conta(id):
    conta = Conta.query.filter_by(
        id=id, familia_id=current_user.familia_id
    ).first_or_404()

    nome = (request.form.get("nome") or "").strip()
    tipo = (request.form.get("tipo") or "").strip()

    if not nome or not tipo:
        flash("Nome e tipo da conta são obrigatórios.", "danger")
        return redirect(url_for("contas.listar"))

    novo_saldo_inicial = _ler_saldo(request.form.get("saldo_inicial"))
    if novo_saldo_inicial is None:
        flash("Saldo inválido. Use um número com ponto ou vírgula (ex.: 1.234,56).", "danger")
        return redirect(url_for("contas.listar"))

    data_formatada, erro_data = _ler_data(request.form.get("data"))
    if erro_data:
        flash(erro_data, "danger")
        return redirect(url_for("contas.listar"))

    try:
        logo_filename = salvar_logo(request.files.get('logo'), _pasta_logos())
    except LogoInvalidoError as e:
        flash(str(e), "danger")
        return redirect(url_for("contas.listar"))

    dados = conta_service.EditarContaInput(
        nome=nome,
        data=data_formatada or conta.data,  # data em branco: mantém a atual
        saldo_inicial=float(novo_saldo_inicial),
        tipo=tipo,
        logo_filename=logo_filename,
    )
    mensagem = conta_service.atualizar_conta(conta, dados)
    flash(mensagem, "success")
    return redirect(url_for("contas.listar"))


@contas_bp.route("/excluir/<int:id>", methods=["POST"])
@login_required
def excluir_conta(id):
    # TRAVA DE SEGURANÇA: Garante que a conta pertence à família
    conta = Conta.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()

    try:
        mensagem = conta_service.excluir_conta(conta, familia_id=current_user.familia_id)
        flash(mensagem, "success")
    except conta_service.ContaComSaldoError as e:
        flash(str(e), "warning")
    except conta_service.ContaComPendenciaError as e:
        flash(str(e), "danger")

    return redirect(url_for("contas.listar"))


@contas_bp.route("/reativar/<int:id>", methods=["POST"])
@login_required
def reativar_conta(id):
    conta = Conta.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    flash(conta_service.reativar_conta(conta), "success")
    return redirect(url_for("contas.listar"))
