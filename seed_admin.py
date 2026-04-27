"""
Script para criar o usuário admin no banco de dados.

Uso:
    python seed_admin.py

Lê as credenciais das variáveis de ambiente:
    ADMIN_USERNAME  (padrão: admin)
    ADMIN_EMAIL     (obrigatório)
    ADMIN_PASSWORD  (obrigatório — será pedido interativamente se não definido)
"""

import asyncio
import getpass
import os
import sys

from dotenv import load_dotenv

load_dotenv()


async def main() -> None:
    from db.engine import create_tables, AsyncSessionLocal
    from db.models import User
    from auth.service import hash_password
    from sqlalchemy import select

    username = os.getenv("ADMIN_USERNAME", "admin").strip()
    email = os.getenv("ADMIN_EMAIL", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "").strip()

    if not email:
        email = input("E-mail do admin: ").strip()
    if not email:
        print("ERRO: e-mail é obrigatório.")
        sys.exit(1)

    if not password:
        password = getpass.getpass("Senha do admin (mín. 8 caracteres): ")
        password_confirm = getpass.getpass("Confirmar senha: ")
        if password != password_confirm:
            print("ERRO: as senhas não coincidem.")
            sys.exit(1)

    if len(password) < 8:
        print("ERRO: a senha deve ter pelo menos 8 caracteres.")
        sys.exit(1)

    await create_tables()

    async with AsyncSessionLocal() as db:
        # Verifica se já existe
        result = await db.execute(select(User).where(User.username == username))
        existing = result.scalar_one_or_none()

        if existing:
            print(f"Usuário '{username}' já existe. Atualizando senha e e-mail...")
            existing.email = email.lower()
            existing.password_hash = hash_password(password)
            existing.role = "admin"
            existing.is_active = True
            await db.commit()
            print(f"Usuário '{username}' atualizado com sucesso.")
        else:
            user = User(
                username=username,
                email=email.lower(),
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
            )
            db.add(user)
            await db.commit()
            print(f"Usuário admin '{username}' criado com sucesso!")

    print("\nPronto. Você já pode iniciar o servidor com:")
    print("  uvicorn main:app --host 0.0.0.0 --port 8000")


if __name__ == "__main__":
    asyncio.run(main())
