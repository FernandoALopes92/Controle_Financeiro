import traceback, random, hashlib, uuid
from flask import Blueprint, jsonify, render_template, redirect, url_for, request, flash, current_app
from app.models import db, MovimentacaoCartao, MeioPagamento, Categoria, Usuario, Fatura, Conta
from flask_login import login_required, current_user
from sqlalchemy import func, extract, or_
from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from dateutil.relativedelta import relativedelta  # instale com: pip install python-dateutil
from app.utils.db_utils import get_meios_pagamento, get_categorias, get_contas
from app.utils.request_utils import int_arg
from calendar import monthrange
from app.services import cartao_service
from app.services.cartao_service import (
    NovaMovimentacaoInput,
    EditarMovimentacaoInput,
    converter_valor_para_decimal,
    eh_ajuste_rotativo,
)

def _resposta_cartao(is_ajax, *, sucesso, msg, tipo="info", status=200):
    """Função auxiliar para padronizar respostas AJAX vs Redirect/Flash."""
    if is_ajax:
        payload = {"sucesso": sucesso, "mensagem": msg} if sucesso else {"sucesso": False, "erro": msg}
        return jsonify(payload), status
    
    flash(msg, tipo)
    return redirect(url_for("cartao.listar_movimentacoes_cartao"))


cartao_bp = Blueprint("cartao", __name__, url_prefix="/cartao")

def gerar_cor_categoria(nome):

    if not nome:
        return "hsl(0, 0%, 90%)"

    cores = [
        "hsl(173, 72%, 42%)",  # Turquesa
        "hsl(340, 72%, 52%)",  # Rosa
        "hsl(8, 78%, 55%)",    # Coral
        "hsl(48, 88%, 48%)",   # Amarelo
        "hsl(142, 58%, 42%)",  # Verde
        "hsl(265, 58%, 55%)",  # Violeta
        "hsl(215, 78%, 52%)",  # Azul
        "hsl(24, 82%, 52%)",   # Laranja
        "hsl(195, 72%, 44%)",  # Azul petróleo
        "hsl(320, 62%, 52%)",  # Magenta
        "hsl(0, 72%, 52%)",    # Vermelho
        "hsl(290, 52%, 55%)"   # Roxo
    ]

    hash_obj = hashlib.md5(nome.encode("utf-8"))
    hash_int = int(hash_obj.hexdigest()[:8], 16)

    indice = hash_int % len(cores)

    return cores[indice]


@cartao_bp.route("/mov_cartao")
@login_required
def listar_movimentacoes_cartao():
    familia_id = current_user.familia_id

    # Obter os anos distintos de faturas (Segurança: Apenas da família logada)
    anos = db.session.query(Fatura.ano).filter_by(familia_id=familia_id).distinct().order_by(Fatura.ano.desc()).all()
    anos = [ano[0] for ano in anos] if anos else [datetime.now().year]

    # Filtros capturados da URL
    # int_arg nunca estoura erro 500 com "?ano=abc" ou "?mes=99": cai no mês/ano atual
    ano_filtro = int_arg('ano', datetime.now().year, minimo=2000, maximo=2100)
    mes_filtro = int_arg('mes', datetime.now().month, minimo=1, maximo=12)
    cartao_filtro = request.args.get('cartao_id', type=int)
    categoria_filtro = request.args.get('categoria_id', type=int)

    meses = [
        ("Janeiro", 1), ("Fevereiro", 2), ("Março", 3), ("Abril", 4),
        ("Maio", 5), ("Junho", 6), ("Julho", 7), ("Agosto", 8),
        ("Setembro", 9), ("Outubro", 10), ("Novembro", 11), ("Dezembro", 12)
    ]

    # Buscar faturas abertas do mês/ano filtrado DA FAMÍLIA
    faturas = Fatura.query.filter_by(mes=mes_filtro, ano=ano_filtro, familia_id=familia_id).all()
    fatura_ids = [f.id for f in faturas]

    # --- MOTOR DE BUSCA COM FILTROS ATIVADOS E BLINDADOS ---
    query_mov = MovimentacaoCartao.query.filter(
        MovimentacaoCartao.fatura_id.in_(fatura_ids),
        MovimentacaoCartao.familia_id == familia_id
    )

    if cartao_filtro:
        query_mov = query_mov.filter(MovimentacaoCartao.cartao_id == cartao_filtro)
    
    if categoria_filtro:
        query_mov = query_mov.filter(MovimentacaoCartao.categoria_id == categoria_filtro)

    mov_cartao = query_mov.order_by(MovimentacaoCartao.data_compra.desc()).all()
    ajustes_rotativo_ids = {mov.id for mov in mov_cartao if eh_ajuste_rotativo(mov)}

    # CAPTURA APENAS O QUE FOI USADO NA TABELA ATUAL ---
    cartoes_usados = sorted(list({mov.cartao.nome for mov in mov_cartao if mov.cartao}))
    categorias_usadas = sorted(list({mov.categoria.nome if mov.categoria else 'Rotativo / Ajuste' for mov in mov_cartao}))

    meios = get_meios_pagamento()
    categorias = get_categorias('despesa')
    contas = get_contas()

    # Selecionar a fatura mais recente por cartão
    faturas_unicas = {}
    for f in faturas:
        if f.cartao_id not in faturas_unicas:
            faturas_unicas[f.cartao_id] = f
        else:
            atual = faturas_unicas[f.cartao_id]
            if (f.ano, f.mes) > (atual.ano, atual.mes):
                faturas_unicas[f.cartao_id] = f

    faturas_ordenadas = sorted(faturas_unicas.values(), key=lambda f: (f.data_vencimento is None, f.data_vencimento or date.max))

    # Calcular saldo total por cartão (Geral do mês, independente do filtro visual)
    saldo_anterior_por_fatura = {}

    for f in faturas_ordenadas:
        saldo_anterior = sum(
            mov.valor
            for mov in f.movimentacoes
            if (
                (mov.descricao or "").strip().casefold().startswith(
                    "saldo pendente fatura ".casefold()
                )
                and mov.valor > 0
            )
        )

        saldo_anterior_por_fatura[f.id] = float(saldo_anterior)

    # Calcular saldo total por cartão.
    total_saldo = {meio.id: 0.00 for meio in meios}

    for f in faturas_ordenadas:
        total_fatura = sum(mov.valor for mov in f.movimentacoes)
        total_saldo[f.cartao_id] = float(total_fatura)

    total_saldo_total = sum(total_saldo.values())

    # Agrupar valores por categoria BASEADO NOS FILTROS ATIVOS para os gráficos
    valores_por_categoria = {}
    compras_para_grafico = [mov for mov in mov_cartao if not eh_ajuste_rotativo(mov)]
    total_filtrado = sum(mov.valor for mov in compras_para_grafico)

    for mov in compras_para_grafico:
        cat = mov.categoria.nome if mov.categoria else "Sem categoria"
        valores_por_categoria.setdefault(cat, 0)
        valores_por_categoria[cat] += mov.valor

    categorias_valores = []
    for nome, valor in valores_por_categoria.items():
        percentual = (float(valor) / float(total_filtrado) * 100) if total_filtrado else 0
        categorias_valores.append({
            'nome': nome,
            'valor': round(valor, 2),
            'percentual': round(percentual, 1),
            'cor': gerar_cor_categoria(nome)
        })

    categorias_valores.sort(key=lambda x: x['valor'], reverse=True)

    # quais lançamentos têm parcelas/recorrências seguintes (para oferecer "esta e as próximas")
    ids_com_proximas = cartao_service.ids_com_proximas(mov_cartao, current_user.familia_id)


    return render_template(
        "cartao/mov_cartao.html",
        ano_filtro=ano_filtro,
        mes_filtro=mes_filtro,
        cartao_filtro=cartao_filtro, # Retornado para o HTML marcar o Select
        categoria_filtro=categoria_filtro, # Retornado para o HTML marcar o Select
        anos=anos,
        meses=meses,
        mov_cartao=mov_cartao,
        ajustes_rotativo_ids=ajustes_rotativo_ids,
        ids_com_proximas=ids_com_proximas,
        meios=meios,
        categorias=categorias,
        contas=contas,
        faturas=faturas_ordenadas,
        saldo_anterior_por_fatura=saldo_anterior_por_fatura,
        total_saldo=total_saldo,
        total_saldo_total=total_saldo_total,
        categorias_valores=categorias_valores,
        cartoes_usados=cartoes_usados,
        categorias_usadas=categorias_usadas,
        date=date,
        gerar_cor_pastel=gerar_cor_categoria
    )


@cartao_bp.route("/mov_cartao/nova", methods=["GET", "POST"])
@login_required
def nova_movimentacao_cartao():
    if request.method == "POST":
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        valor = converter_valor_para_decimal(request.form.get("valor", "").strip())
        if valor is None:
            msg = f"O valor '{request.form.get('valor', '')}' não é válido. Use 100.00 ou 100,00."
            return _resposta_cartao(is_ajax, sucesso=False, msg=msg, tipo="danger", status=400)
        if valor <= 0:
            # O sinal vem do marcador "Estorno / Crédito", nunca de um valor negativo digitado.
            msg = "O valor deve ser maior que zero (para um estorno, marque a opção Estorno / Crédito)."
            return _resposta_cartao(is_ajax, sucesso=False, msg=msg, tipo="danger", status=400)

        # Data/ids inválidos são erro de DIGITAÇÃO (400), não erro do servidor (500).
        try:
            descricao = request.form["descricao"]
            data_compra = datetime.strptime(request.form["data"], "%Y-%m-%d")
            cartao_id = int(request.form["meio_pagamento_id"])
            categoria_id = int(request.form["categoria_id"])
            numero_parcelas = int(request.form.get("numero_parcelas") or 1)
        except (ValueError, KeyError):
            msg = "Dados inválidos. Confira descrição, data, cartão e categoria."
            return _resposta_cartao(is_ajax, sucesso=False, msg=msg, tipo="danger", status=400)

        try:
            dados = NovaMovimentacaoInput(
                descricao=descricao,
                valor=valor,
                data_compra=data_compra,
                cartao_id=cartao_id,
                categoria_id=categoria_id,
                fatura_mes_ano=request.form.get("fatura_mes_ano", ""),
                tipo_pagamento=request.form.get("tipo_pagamento", ""),
                tipo_valor=request.form.get("tipo_valor"),
                numero_parcelas=numero_parcelas,
                replicar=request.form.get("replicar", "nao"),
                is_estorno=request.form.get("is_estorno") == "true",
            )
            msg, _ = cartao_service.criar_movimentacao(
                dados,
                usuario_id=current_user.id,
                familia_id=current_user.familia_id,
            )
            return _resposta_cartao(is_ajax, sucesso=True, msg=msg, tipo="success")
        except cartao_service.FaturaFechadaError as e:
            return _resposta_cartao(is_ajax, sucesso=False, msg=str(e), tipo="warning", status=400)
        except cartao_service.CartaoServiceError as e:
            return _resposta_cartao(is_ajax, sucesso=False, msg=str(e), tipo="danger", status=400)
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Erro ao salvar movimentação de cartão")
            return _resposta_cartao(
                is_ajax, sucesso=False,
                msg="Ocorreu um erro inesperado ao salvar. Tente novamente.",
                tipo="danger", status=500,
            )

    meios = get_meios_pagamento()
    categorias = get_categorias('despesa')  # já filtra por família e só traz ativas
    return render_template("cartao/modal_mov_cartao.html", meios=meios, categorias=categorias)


@cartao_bp.route("/mov_cartao/<int:id>/edit", methods=["GET", "POST"])
@login_required
def editar_movimentacao_cartao(id):
    # BLINDADO PARA IDOR: Filtra sempre pela família do usuário logado
    mov_cartao = MovimentacaoCartao.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    if eh_ajuste_rotativo(mov_cartao):
        msg = "Este lançamento é automático e não pode ser editado ou excluído individualmente."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"sucesso": False, "erro": msg}), 400
        flash(msg, "warning")
        return redirect(url_for("cartao.listar_movimentacoes_cartao"))
    meios = get_meios_pagamento()
    categorias = Categoria.query.filter(
        Categoria.categoria_pai_id.isnot(None), Categoria.tipo == 'despesa',
        Categoria.familia_id == current_user.familia_id,
        or_(Categoria.status.is_(True), Categoria.id == mov_cartao.categoria_id),
    ).order_by(Categoria.nome.asc()).all()

    if request.method == "POST":
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

        try:
            valor_novo = converter_valor_para_decimal(request.form.get("valor", "").strip())
            if valor_novo is None:
                raise cartao_service.ValorInvalidoError(request.form.get("valor", ""))

            try:
                descricao_nova = request.form["descricao"]
                data_nova = datetime.strptime(request.form["data"], "%Y-%m-%d")
                cartao_novo = int(request.form["meio_pagamento_id"])
                categoria_nova = int(request.form["categoria_id"])
            except (ValueError, KeyError):
                raise cartao_service.CartaoServiceError("Dados inválidos. Confira descrição, data, cartão e categoria.")
            dados = EditarMovimentacaoInput(
                descricao=descricao_nova,
                valor=valor_novo,
                data_compra=data_nova,
                cartao_id=cartao_novo,
                categoria_id=categoria_nova,
                fatura_mes_ano=request.form.get("fatura_mes_ano", ""),
                is_estorno=request.form.get("is_estorno") == "true",
                alterar_proximas=request.form.get("alterar_proximas") == "true",
            )

            msg = cartao_service.atualizar_movimentacao(
                mov_cartao, dados, familia_id=current_user.familia_id
            )
            return _resposta_cartao(is_ajax, sucesso=True, msg=msg, tipo="success")

        except cartao_service.FaturaFechadaError as e:
            db.session.rollback()
            return _resposta_cartao(is_ajax, sucesso=False, msg=str(e), tipo="warning", status=400)
            
        except cartao_service.ValorInvalidoError as e:
            return _resposta_cartao(is_ajax, sucesso=False, msg=str(e), tipo="danger", status=400)
            
        except cartao_service.CartaoServiceError as e:
            db.session.rollback()
            return _resposta_cartao(is_ajax, sucesso=False, msg=str(e), tipo="danger", status=400)
            
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Erro ao atualizar movimentação de cartão")
            return _resposta_cartao(
                is_ajax, sucesso=False,
                msg="Ocorreu um erro inesperado ao atualizar. Tente novamente.",
                tipo="danger", status=500,
            )

    return render_template("cartao/modal_mov_cartao.html", meios=meios, categorias=categorias, mov=mov_cartao)

@cartao_bp.route("/mov_cartao/<int:id>/excluir", methods=["POST"])
@login_required
def deletar_movimentacao_cartao(id):
    # BLINDADO PARA IDOR
    mov_cartao = MovimentacaoCartao.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    if eh_ajuste_rotativo(mov_cartao):
        msg = "Este lançamento é automático e não pode ser editado ou excluído individualmente."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"sucesso": False, "erro": msg}), 400
        flash(msg, "warning")
        return redirect(url_for("cartao.listar_movimentacoes_cartao", ano=request.args.get("ano"), mes=request.args.get("mes")))

    excluir_todas = request.form.get("excluir_todas") == "true"
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    ano_filtro = request.args.get('ano')
    mes_filtro = request.args.get('mes')

    try:
        # Chama a função que já existe no seu cartao_service!
        cartao_service.excluir_movimentacao(
            mov_cartao,
            familia_id=current_user.familia_id,
            excluir_todas=excluir_todas
        )

        msg = "Exclusão realizada com sucesso."
        if is_ajax:
            return jsonify({"sucesso": True, "mensagem": msg})
        
        flash(msg, "success")
        return redirect(url_for("cartao.listar_movimentacoes_cartao", ano=ano_filtro, mes=mes_filtro))

    except cartao_service.CartaoServiceError as e:
        db.session.rollback()
        erro_msg = str(e)

        if is_ajax:
            return jsonify({"sucesso": False, "erro": erro_msg}), 400

        flash(erro_msg, "warning")
        return redirect(url_for("cartao.listar_movimentacoes_cartao", ano=ano_filtro, mes=mes_filtro))

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Falha ao excluir movimentação de cartão %s", id)
        erro_msg = "Falha ao excluir a movimentação. Tente novamente."
        
        if is_ajax:
            return jsonify({"sucesso": False, "erro": erro_msg}), 400
            
        flash(erro_msg, "danger")
        return redirect(url_for("cartao.listar_movimentacoes_cartao", ano=ano_filtro, mes=mes_filtro))

@cartao_bp.route('/mov_cartao/editar/<int:id>', methods=['GET'])
@login_required
def obter_movimentacao_cartao(id):
    # BLINDADO PARA IDOR
    mov = MovimentacaoCartao.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    if eh_ajuste_rotativo(mov):
        return jsonify({"sucesso": False, "erro": "Este lançamento é automático e não pode ser editado ou excluído individualmente."}), 400

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        tem_proximas = bool(cartao_service.parcelas_seguintes(mov, current_user.familia_id))
        return jsonify({
            'id': mov.id,
            'descricao': mov.descricao,
            'valor': Decimal(mov.valor),
            'data_compra': mov.data_compra.strftime('%Y-%m-%d'),
            'categoria_id': mov.categoria_id,
            'meio_pagamento_id': mov.cartao_id,
            'numero_parcelas': mov.numero_parcelas,
            'parcela_atual': mov.parcela_atual,
            'fatura_id_mes': mov.fatura.mes,
            'fatura_id_ano': mov.fatura.ano,
            "compra_grupo_id": mov.compra_grupo_id,
            "tem_proximas": tem_proximas
        })

    return redirect(url_for('cartao.listar_movimentacoes_cartao'))

@cartao_bp.route("/fatura_original/<int:id>", methods=["GET"])
@login_required
def buscar_fatura_original(id):
    from app.models import Fatura 
    
    # BLINDADO PARA IDOR
    mov_cartao = MovimentacaoCartao.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    fatura = Fatura.query.filter_by(id=mov_cartao.fatura_id, familia_id=current_user.familia_id).first()
    
    if fatura:
        meses = {
            1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril', 5: 'Maio', 6: 'Junho', 
            7: 'Julho', 8: 'Agosto', 9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
        }
        texto_fatura = f"{meses.get(fatura.mes, str(fatura.mes))}/{fatura.ano} (Fatura Original)"
        return jsonify({
            "mes": fatura.mes,
            "ano": fatura.ano,
            "texto_fatura": texto_fatura
        })
    else:
        return jsonify({"erro": "Fatura não encontrada"}), 404