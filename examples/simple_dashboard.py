#!/usr/bin/env python3
"""Пример: минимальный Dash-дашборд с графиком."""
from dash import Dash, dcc, html
import plotly.graph_objects as go
import numpy as np

app = Dash(__name__)

x = np.arange(100)
y = np.cumsum(np.random.randn(100)) + 3600

app.layout = html.Div([
    html.H1("GRETA — пример"),
    dcc.Graph(figure=go.Figure(
        data=[go.Scatter(x=x, y=y, mode='lines', name='Цена')],
        layout=go.Layout(title="Демо-график", template="plotly_dark")
    )),
])

if __name__ == "__main__":
    app.run(debug=False)
