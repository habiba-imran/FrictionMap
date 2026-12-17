"""Initialize a product store; no destructive automatic migrations."""
import argparse
import os
from .config import Settings,database_url
from .database import Database,SCHEMA_VERSION


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['init','migrate-ingestion-v2','init-ingestion-v2-test','init-ingestion-v2-fresh','init-postgres'])
    parser.add_argument('--runtime-role',help='Existing restricted PostgreSQL login role; required for production initialization')
    args=parser.parse_args()
    settings=Settings.from_env()
    if args.command=='init-postgres':
        if settings.database_engine!='postgresql': raise ValueError('Choose the PostgreSQL engine explicitly')
        if settings.environment=='production' and not args.runtime_role:
            raise ValueError('Production initialization requires a separate runtime role')
        from .postgres_store import initialize_schema
        url=database_url(os.environ.get('FRICTIONMAP_PRODUCT_MIGRATION_URL') or settings.database_url,settings.environment)
        initialize_schema(url,runtime_role=args.runtime_role)
        print('Product PostgreSQL schema 2: initialized or verified; no records reset.')
        return
    if settings.database_engine!='sqlite' or args.runtime_role:
        raise ValueError('SQLite commands require the SQLite engine')
    database=Database(settings.database)
    if args.command in ('migrate-ingestion-v2','init-ingestion-v2-test','init-ingestion-v2-fresh'):
        if args.command!='init-ingestion-v2-fresh' and settings.environment!='test':
            raise ValueError('Step 16.2 is incomplete; migrate only isolated test databases')
        if args.command=='init-ingestion-v2-fresh' and settings.environment not in ('development','test'):
            raise ValueError('Fresh schema 2 initialization requires a local development or test environment')
        if args.command in ('init-ingestion-v2-test','init-ingestion-v2-fresh'):
            settings.database.parent.mkdir(parents=True,exist_ok=True)
            try: settings.database.touch(exist_ok=False)
            except FileExistsError:
                raise ValueError('Fresh initialization requires a new database path')
            database.initialize()
        database.migrate_ingestion_v2()
    else:
        database.initialize()
    with database.connect() as db:
        version=db.execute('PRAGMA user_version').fetchone()[0]
    print(f'Product database schema {version}: initialized or already current.')


if __name__=='__main__': main()
