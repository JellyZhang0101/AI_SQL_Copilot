from __future__ import annotations

import pandas as pd
import plotly.express as px

from .models import ChartSpec


def _numeric_columns(dataframe: pd.DataFrame) -> list[str]:
    return dataframe.select_dtypes(include="number").columns.tolist()


def _looks_temporal(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if series.dtype == "object":
        converted = pd.to_datetime(series, errors="coerce")
        return bool(converted.notna().mean() >= 0.8)
    return False


def build_chart(dataframe: pd.DataFrame, chart: ChartSpec):
    if dataframe.empty or chart.type in {"none", "table"}:
        return None

    numeric = _numeric_columns(dataframe)
    columns = dataframe.columns.tolist()
    x = chart.x if chart.x in columns else None
    y = chart.y if chart.y in columns else None
    chart_type = chart.type

    if chart_type == "auto":
        if len(columns) >= 2 and numeric:
            y = y or numeric[0]
            x_candidates = [column for column in columns if column != y]
            x = x or (x_candidates[0] if x_candidates else None)
            if x and _looks_temporal(dataframe[x]):
                chart_type = "line"
            else:
                chart_type = "bar"
        else:
            return None

    if not x or not y:
        return None

    title = chart.title or "查询结果可视化"
    if chart_type == "line":
        return px.line(dataframe, x=x, y=y, markers=True, title=title)
    if chart_type == "scatter":
        return px.scatter(dataframe, x=x, y=y, title=title)
    if chart_type == "bar":
        return px.bar(dataframe, x=x, y=y, title=title)
    return None
