# capsules

REST API for [capKeep](https://github.com/Shikharishere/capKeep) — lets users store images and files in digital time capsules with a set reminder date.

This was the first REST API I ever built and my introduction to ORMs (via SQLAlchemy).

> **Note:** This service is archived and no longer deployed (originally hosted on Azure App Service).

## Stack
- **Framework:** Flask
- **ORM:** SQLAlchemy
- **Database:** Azure Database for PostgreSQL
- **Storage:** Azure Blob Storage
- **Hosting (originally):** Azure App Service

## Local Setup
```bash
git clone https://github.com/Shikharishere/capsules.git
cd capsules
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Set your environment variables (database URL, Azure Blob Storage credentials, etc.), then run:
```bash
flask run
```
