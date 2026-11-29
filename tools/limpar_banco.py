from app import create_app
from app.models import db, MovimentacaoCartao, Fatura

app = create_app()

with app.app_context():
    # Script destrutivo: mostra QUAL banco vai ser afetado e pede confirmação
    # antes de apagar (para não rodar por engano contra o banco oficial).
    banco = db.engine.url.render_as_string(hide_password=True)
    print("⚠️  ATENÇÃO: isto apaga TODAS as movimentações de cartão e TODAS as faturas.")
    print(f"   Banco: {banco}")
    if input("   Digite APAGAR para confirmar: ").strip() != "APAGAR":
        print("Cancelado. Nada foi alterado.")
        raise SystemExit(0)

    print("🧹 Iniciando limpeza dos dados de cartão...")
    
    # Apaga todas as movimentações de cartão
    apagados_mov = MovimentacaoCartao.query.delete()
    
    # Apaga todas as faturas (para zerar os saldos e elas serem recriadas do zero)
    apagadas_fat = Fatura.query.delete()
    
    db.session.commit()
    
    print(f"✅ Limpeza concluída!")
    print(f"   - {apagados_mov} movimentações excluídas.")
    print(f"   - {apagadas_fat} faturas excluídas.")