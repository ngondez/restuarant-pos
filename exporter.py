# utils/exporter.py
import pandas as pd
from io import BytesIO
from flask import Response

def df_to_excel_response(df: pd.DataFrame, filename: str) -> Response:
    """Convert DataFrame to Excel download response"""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    output.seek(0)

    return Response(
        output.read(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
