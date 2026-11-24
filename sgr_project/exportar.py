import openpyxl
from django.http import HttpResponse

# Prefijos que Excel/LibreOffice interpretan como inicio de fórmula o control.
PREFIJOS_FORMULA = ('=', '+', '-', '@', '\t', '\r')


def sanear_celda(valor):
    """Neutraliza la inyección de fórmulas (CWE-1236) en celdas de texto.

    Si el texto comienza con un carácter peligroso, se antepone un apóstrofo
    para que la hoja lo trate como texto plano y no ejecute la fórmula.
    """
    if isinstance(valor, str) and valor and valor[0] in PREFIJOS_FORMULA:
        return f"'{valor}"
    return valor


def exportar_excel(nombre_archivo, titulo_hoja, encabezados, filas):
    """Genera una respuesta .xlsx con los datos ya filtrados y sin datos sensibles."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = titulo_hoja[:31] or 'Datos'
    ws.append([sanear_celda(celda) for celda in encabezados])
    for fila in filas:
        ws.append([sanear_celda(celda) for celda in fila])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    wb.save(response)
    return response
