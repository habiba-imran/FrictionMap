"""Initialize or verify schema v1; no destructive automatic migrations."""
import argparse
from .config import Settings
from .database import Database,SCHEMA_VERSION


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['init'])
    parser.parse_args()
    settings=Settings.from_env()
    Database(settings.database).initialize()
    print(f'Product database schema {SCHEMA_VERSION}: initialized or already current.')


if __name__=='__main__': main()
