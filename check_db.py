import sqlite3
conn = sqlite3.connect('c:/Users/HP/Desktop/KN_DataBase/data/leads.db')
conn.row_factory = sqlite3.Row
rows = conn.execute('SELECT id, nom_cabinet, note_google, nb_avis, reviews FROM leads ORDER BY id DESC LIMIT 5').fetchall()
for r in rows:
    rev = r["reviews"][:80] if r["reviews"] else "None"
    print(f'#{r["id"]} {r["nom_cabinet"]}: note={r["note_google"]}, avis={r["nb_avis"]}, reviews={rev}')
conn.close()
