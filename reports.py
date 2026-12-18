"""Read the same named SELECT statements for the browser and the CLI."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

SOURCE = Path(__file__).with_name('reports.sql')


def queries():
    sections = SOURCE.read_text(encoding='utf-8').split('-- report: ')
    if sections[0].strip() or len(sections) == 1:
        raise ValueError('Ожидается заголовок отчёта в reports.sql')
    for section in sections[1:]:
        title, sql = section.strip().split('\n', 1)
        yield title, sql.strip()


def reports(db):
    result = []
    for title, sql in queries():
        cursor = db.execute(sql)
        result.append({'title': title, 'sql': sql,
                       'columns': [field[0] for field in cursor.description],
                       'rows': [tuple(row) for row in cursor]})
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Сводки по сохранённой смене')
    parser.add_argument('database', type=Path)
    path = parser.parse_args().database.resolve()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        for report in reports(db):
            print('\n' + report['title'])
            print(*report['columns'], sep='\t')
            for row in report['rows']:
                print(*('—' if v is None else v for v in row), sep='\t')
