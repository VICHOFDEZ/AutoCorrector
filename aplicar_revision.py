"""Aplica una revisión humana a un Excel de revisión: CAMBIOS (azul), ACEPTADAS (SUBIR=SI, llena vacías en verde), resto SUBIR=NO."""
import openpyxl, json, sys
from openpyxl.styles import PatternFill
from openpyxl.comments import Comment
AZUL = PatternFill("solid", fgColor="BDD7EE"); VERDE = PatternFill("solid", fgColor="C6EFCE")

def aplicar(src, dst, cambios, aceptadas, intactas=(), pendientes=()):
    wb = openpyxl.load_workbook(src); ws = wb['Revisión']
    hdr = [c.value for c in ws[1]]
    cP = hdr.index(next(h for h in hdr if str(h).startswith('PUNTAJE FINAL')))+1
    cC = hdr.index('COMENTARIO FINAL')+1; cS = hdr.index('SUBIR')+1
    vistos, n, no = set(), {'cambio':0,'acept':0,'no':0}, []
    for row in range(2, ws.max_row+1):
        key = (ws.cell(row,1).value, str(ws.cell(row,2).value))
        if key[0] in intactas: continue
        P, C, S = ws.cell(row,cP), ws.cell(row,cC), ws.cell(row,cS)
        if key in cambios:
            p, c = cambios[key]
            if P.value != p:
                P.comment = Comment(f"Cambiado en la revisión (IA: {ws.cell(row,5).value})", "Revisión")
                P.fill = AZUL
            P.value = p; P.number_format = '@'; S.value = 'SI'
            if c is not False:          # False = dejar el comentario como está
                C.value = c or None; C.fill = AZUL
            n['cambio'] += 1
        elif key in aceptadas:
            if P.value in (None, ''):
                P.value = aceptadas[key]; P.number_format = '@'; P.fill = VERDE
            S.value = 'SI'; n['acept'] += 1
        else:
            S.value = 'NO'; n['no'] += 1; no.append(key)
        vistos.add(key)
    faltan = (set(cambios) | set(aceptadas)) - vistos
    assert not faltan, faltan
    wb.save(dst); return n, no
