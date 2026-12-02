from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, request, jsonify, url_for
from flask_login import current_user, login_required

from app.models import MeioPagamento, Fatura
from app.services import cartao_service, fatura_service
from app.utils.valores import converter_valor_para_decimal

fatura_bp = Blueprint('faturas', __name__, url_prefix='/faturas')

# CORREÇÃO: removido o locale.setlocale(locale.LC_TIME, 'pt_BR.UTF-8') que
# existia aqui. Ele exigia que o idioma "português do Brasil" estivesse
# instalado no sistema operacional onde o Flask roda — o que quebrava o app
# (erro "unsupported locale setting") em ambientes que não têm esse idioma
# instalado, como o Ubuntu limpo usado pelo GitHub Actions. Os nomes de mês
# em português agora vêm de um dicionário fixo (veja cartao_service.py e a
# função obter_nome_fatura logo abaixo), sem depender do sistema operacional.


@fatura_bp.route('/prever_fatura', methods=['POST'])
@login_required
def prever_fatura():
    data = request.json
    data_compra_str = data.get('data_compra')
    meio_pagamento_id = data.get('meio_pagamento_id')

    if not data_compra_str or not meio_pagamento_id:
        return jsonify({'erro': 'Data da compra e cartão são obrigatórios.'}), 400

    try:
        data_compra = datetime.strptime(data_compra_str, '%Y-%m-%d').date()
        meio_pagamento_id = int(meio_pagamento_id)
        parcela_atual = max(int(data.get('parcela_atual') or 1), 1)
    except Exception:
        return jsonify({'erro': 'Dados inválidos.'}), 400

    cartao = MeioPagamento.query.filter_by(id=meio_pagamento_id, familia_id=current_user.familia_id).first()
    if not cartao:
        return jsonify({'erro': 'Cartão não encontrado.'}), 404

    opcoes = cartao_service.prever_opcoes_fatura(cartao, data_compra, parcela_atual)
    return jsonify({'opcoes': opcoes})


def _buscar_fatura_ou_404(fatura_id):
    return Fatura.query.filter_by(id=fatura_id, familia_id=current_user.familia_id).first_or_404()


@fatura_bp.route("/fatura/<int:fatura_id>/fechar", methods=["POST"])
@login_required
def fechar_fatura(fatura_id):
    fatura = _buscar_fatura_ou_404(fatura_id)
    try:
        mensagem = fatura_service.fechar_fatura(
            fatura, usuario_id=current_user.id, familia_id=current_user.familia_id
        )
        flash(mensagem, "success")
    except fatura_service.FaturaJaFechadaError as e:
        flash(str(e), "info")
    return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))


@fatura_bp.route('/fatura/<int:fatura_id>/reabrir', methods=['POST'])
@login_required
def reabrir_fatura(fatura_id):
    fatura = _buscar_fatura_ou_404(fatura_id)
    try:
        mensagem = fatura_service.reabrir_fatura(fatura, familia_id=current_user.familia_id)
        flash(mensagem, "success")
    except fatura_service.FaturaJaAbertaError as e:
        flash(str(e), "info")
    except fatura_service.FaturaServiceError as e:
        flash(str(e), "warning")
    return redirect(request.referrer or url_for('cartao.listar_movimentacoes_cartao'))


@fatura_bp.route('/fatura/<int:fatura_id>/pagar', methods=['POST'])
@login_required
def pagar_fatura(fatura_id):
    fatura = _buscar_fatura_ou_404(fatura_id)

    conta_id = request.form.get('conta_id')
    valor_str = request.form.get('valor')
    data_pagamento_str = request.form.get('data_pagamento')

    if not conta_id or not valor_str or not data_pagamento_str:
        flash("Todos os campos são obrigatórios.", "danger")
        return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))

    # Mesmo conversor de todo o app: aceita "150.5", "150,50" e "1.234,56" e recusa
    # NaN/Infinity, mais de 2 casas decimais e valores absurdos.
    valor = converter_valor_para_decimal(valor_str)
    if valor is None or valor <= 0:
        flash("Valor inválido. Informe um valor maior que zero (ex.: 150,00).", "danger")
        return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))

    try:
        dados = fatura_service.PagamentoFaturaInput(
            conta_id=int(conta_id),
            valor=valor,
            data_pagamento=datetime.strptime(data_pagamento_str, "%Y-%m-%d").date(),
        )
    except ValueError:
        flash("Dados inválidos. Verifique os campos e tente novamente.", "danger")
        return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))

    try:
        mensagem = fatura_service.pagar_fatura(
            fatura, dados, usuario_id=current_user.id, familia_id=current_user.familia_id
        )
        flash(mensagem, "warning" if "parcial" in mensagem else "success")
    except fatura_service.FaturaPrecisaEstarFechadaError as e:
        flash(str(e), "warning")
    except fatura_service.FaturaSemSaldoError as e:
        flash(str(e), "info")
    except fatura_service.FaturaServiceError as e:
        flash(str(e), "danger")
    except Exception:
        current_app.logger.exception("Erro ao pagar fatura %s", fatura_id)
        flash("Erro inesperado ao pagar a fatura. Nada foi alterado; tente novamente.", "danger")

    return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))


@fatura_bp.route('/fatura/<int:fatura_id>/estornar', methods=['POST'])
@login_required
def estornar_pagamento(fatura_id):
    fatura = _buscar_fatura_ou_404(fatura_id)
    try:
        mensagem = fatura_service.estornar_pagamento(
            fatura, familia_id=current_user.familia_id, usuario_id=current_user.id
        )
        flash(mensagem, "success")
    except fatura_service.SemPagamentoParaEstornarError as e:
        flash(str(e), "warning")
    except Exception:
        current_app.logger.exception("Erro ao estornar pagamento da fatura %s", fatura_id)
        flash("Erro inesperado ao estornar o pagamento. Tente novamente.", "danger")

    return redirect(request.referrer or url_for("cartao.listar_movimentacoes_cartao"))


@fatura_bp.route('/fatura_nome/<int:mes>/<int:ano>', methods=['GET'])
@login_required
def obter_nome_fatura(mes, ano):
    meses = {
        1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril', 5: 'Maio', 6: 'Junho',
        7: 'Julho', 8: 'Agosto', 9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
    }
    nome = meses.get(mes, "Desconhecido")
    return jsonify({"texto": f"{nome}/{ano} (Fatura Original)"})