"""The link graph: objects as nodes, and the ontology's links between them.

Adapted from Brother Eye (https://github.com/btowns1041/brother-eye, MIT).

Nothing here knows about particular tables. expand() follows whatever links the
ontology lists, so a new link type appears in the graph by itself.
"""

import psycopg
from psycopg import sql

from ontology.loader import LinkType, Ontology

LIMIT = 25  # neighbours for each link, so one busy node cannot flood the page


def fetch_object(conn: psycopg.Connection, ontology: Ontology, type_name: str, key) -> dict | None:
    """One object by primary key, with only the properties the ontology lists."""
    object_type = ontology.active_objects[type_name]
    columns = list(object_type.properties)
    query = sql.SQL("SELECT {columns} FROM {table} WHERE {key} = %s").format(
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        table=sql.Identifier(object_type.table),
        key=sql.Identifier(object_type.primary_key),
    )
    row = conn.execute(query, (key,)).fetchone()
    return None if row is None else dict(zip(columns, row))


def node(ontology: Ontology, type_name: str, item: dict) -> dict:
    object_type = ontology.active_objects[type_name]
    key = item[object_type.primary_key]
    return {
        "id": f"{type_name}:{key}",
        "type": type_name,
        "type_label": object_type.label,
        "key": key,
        "title": str(item[object_type.title_property]),
    }


def edge(name: str, label: str, source: str, target: str) -> dict:
    return {
        "id": f"{source}>{name}>{target}",
        "type": name,
        "label": label,
        "source": source,
        "target": target,
    }


def linked_keys(conn, link: LinkType, key: int, outgoing: bool) -> tuple[list, int]:
    """The keys at the other end of one link, at most LIMIT, and how many exist."""
    if link.link_table:
        table = link.link_table.table
        near, far = link.link_table.from_column, link.link_table.to_column
        if not outgoing:
            near, far = far, near
    else:
        # A foreign key sits on the "to" side and holds the "from" side's id.
        table = link.foreign_key.table
        near, far = (link.foreign_key.column, "id") if outgoing else ("id", link.foreign_key.column)
    names = {
        "far": sql.Identifier(far),
        "near": sql.Identifier(near),
        "table": sql.Identifier(table),
    }
    # An optional foreign key can be empty, which is not a link. Counting the
    # different keys keeps the total right if a pair is ever stored twice.
    total = conn.execute(
        sql.SQL("SELECT count(DISTINCT {far}) FROM {table} WHERE {near} = %s").format(**names),
        (key,),
    ).fetchone()[0]
    rows = conn.execute(
        sql.SQL(
            "SELECT DISTINCT {far} FROM {table} WHERE {near} = %s AND {far} IS NOT NULL"
            " ORDER BY {far} DESC LIMIT %s"
        ).format(**names),
        (key, LIMIT),
    ).fetchall()
    return [row[0] for row in rows], total


def expand(conn: psycopg.Connection, ontology: Ontology, type_name: str, key: int) -> dict | None:
    """One object, everything linked to it, and the links. None if it is missing.

    "counts" says how many links of each kind are shown out of how many exist,
    so the page can say "25 of 80" instead of hiding the rest silently.
    """
    item = fetch_object(conn, ontology, type_name, key)
    if item is None:
        return None
    centre = node(ontology, type_name, item)
    nodes, edges, counts = {centre["id"]: centre}, {}, []

    for name, link in ontology.active_links.items():
        for outgoing in (True, False):
            here, there = link.from_object, link.to_object
            if not outgoing:
                here, there = there, here
            if here != type_name or link.computed:
                continue
            keys, total = linked_keys(conn, link, key, outgoing)
            for other_key in keys:
                other = node(ontology, there, fetch_object(conn, ontology, there, other_key))
                nodes[other["id"]] = other
                ends = (centre["id"], other["id"])
                item = edge(name, link.label, *(ends if outgoing else reversed(ends)))
                edges[item["id"]] = item
            if total:
                counts.append(
                    {
                        "link": name,
                        "label": link.label,
                        "type": there,
                        "type_label": ontology.active_objects[there].label,
                        "shown": len(keys),
                        "total": total,
                    }
                )
    return {
        "centre": centre["id"],
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "counts": counts,
    }
