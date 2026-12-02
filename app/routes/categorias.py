
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.models import db, Categoria

categorias_bp = Blueprint("categorias", __name__, url_prefix="/categorias")

TIPOS_VALIDOS = ("receita", "despesa")


def _ler_formulario(form, categoria_atual=None):
    """Valida o formulário de categoria. Devolve (dados, None) ou (None, mensagem_de_erro).

    Regras que faltavam: o tipo precisa ser receita/despesa (ele vira o tipo dos
    lançamentos); o pai precisa ser uma categoria PRINCIPAL DA MESMA FAMÍLIA (antes
    dava para pendurar uma subcategoria na família de outra pessoa, ou nela mesma,
    ou digitar um id inexistente e tomar erro 500); e a tela só tem 2 níveis.
    """
    nome = (form.get("nome") or "").strip()
    tipo = (form.get("tipo") or "").strip()
    if not nome or not tipo:
        return None, "Nome e tipo são obrigatórios."
    if tipo not in TIPOS_VALIDOS:
        return None, "Tipo inválido: use receita ou despesa."
    if len(nome) > 100:
        return None, "O nome pode ter no máximo 100 caracteres."

    pai_id = None
    pai_texto = (form.get("categoria_pai_id") or "").strip()
    if pai_texto:
        try:
            pai_id = int(pai_texto)
        except ValueError:
            return None, "Categoria principal inválida."
        pai = Categoria.query.filter_by(id=pai_id, familia_id=current_user.familia_id).first()
        if pai is None:
            return None, "Categoria principal inválida."
        if categoria_atual is not None and pai.id == categoria_atual.id:
            return None, "Uma categoria não pode ser subcategoria de si mesma."
        if pai.categoria_pai_id is not None:
            return None, "Escolha uma categoria principal: subcategorias não podem ter subcategorias."
        if categoria_atual is not None and categoria_atual.subcategorias:
            return None, "Esta categoria tem subcategorias e não pode virar subcategoria."

    return {"nome": nome, "tipo": tipo, "categoria_pai_id": pai_id}, None

@categorias_bp.route("/", methods=["GET", "POST"])
@login_required
def listar():
    if request.method == "POST":
        dados, erro = _ler_formulario(request.form)
        if erro:
            flash(erro, "danger")
        else:
            nova_categoria = Categoria(**dados, familia_id=current_user.familia_id)
            db.session.add(nova_categoria)
            db.session.commit()
            flash("Categoria adicionada com sucesso!", "success")
        return redirect(url_for("categorias.listar"))

    # Busca apenas as categorias principais (que não têm pai) para estruturar a tabela
    categorias_principais = Categoria.query.filter_by(familia_id=current_user.familia_id, categoria_pai_id=None, status=True).order_by(Categoria.nome).all()
    
    # Busca todas as categorias para preencher o <select> do modal
    todas_categorias = Categoria.query.filter_by(familia_id=current_user.familia_id, status=True).order_by(Categoria.nome).all()
    
    # Categorias desativadas (principais ou subcategorias), para poderem ser reativadas
    desativadas = Categoria.query.filter_by(familia_id=current_user.familia_id, status=False).order_by(Categoria.nome).all()

    return render_template(
        "/navbar/categorias.html",
        categorias=categorias_principais,
        todas_categorias=todas_categorias,
        desativadas=desativadas,
    )

@categorias_bp.route("/editar/<int:id>", methods=["POST"])
@login_required
def editar_categoria(id):
    categoria = Categoria.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()    
    dados, erro = _ler_formulario(request.form, categoria_atual=categoria)
    if erro:
        flash(erro, "danger")
        return redirect(url_for("categorias.listar"))

    categoria.nome = dados["nome"]
    categoria.tipo = dados["tipo"]
    categoria.categoria_pai_id = dados["categoria_pai_id"]
    db.session.commit()
    flash("Categoria atualizada com sucesso!", "success")
    return redirect(url_for("categorias.listar"))

@categorias_bp.route("/excluir/<int:id>", methods=["POST"])
@login_required
def excluir_categoria(id):
    categoria = Categoria.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()

    # SOFT DELETE: Apenas desativa a categoria para não quebrar o histórico de gastos
    categoria.status = False
    
    # Se você apagar uma categoria principal, desativa as filhas junto
    for sub in categoria.subcategorias:
        sub.status = False

    db.session.commit()
    flash("Categoria desativada com sucesso! Você pode reativá-la na lista de categorias desativadas.", "success")
    return redirect(url_for("categorias.listar"))


@categorias_bp.route("/reativar/<int:id>", methods=["POST"])
@login_required
def reativar_categoria(id):
    categoria = Categoria.query.filter_by(id=id, familia_id=current_user.familia_id).first_or_404()
    categoria.status = True

    # Uma subcategoria só aparece na tela dentro da categoria principal; se a
    # principal estiver desativada, reativa ela também para não ficar "órfã".
    if categoria.pai is not None and not categoria.pai.status:
        categoria.pai.status = True

    db.session.commit()
    flash("Categoria reativada com sucesso!", "success")
    return redirect(url_for("categorias.listar"))
