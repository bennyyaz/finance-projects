"""Plotly charts for the web app. One light theme (the site is set to light in .streamlit/config.toml).

Colors follow the reference palette of the dataviz method: categorical slots in fixed order (blue, orange, aqua),
a blue-gray-red diverging scale centred on the share price, and ink colors for text, never the series color.
"""
import numpy as np
import plotly.graph_objects as go

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
DIVERGING = [[0.0, "#ec4647"], [0.5, "#efefef"], [1.0, "#257de0"]]  # below price red, at price gray, above blue
FONT = dict(family='system-ui, -apple-system, "Segoe UI", sans-serif', color=INK_2, size=13)


def _style(fig, height=340, title=None, xfmt=None, yfmt=None, xtitle=None, ytitle=None):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40 if title else 10, b=10), font=FONT,
                      title=dict(text=title, font=dict(color=INK, size=15), x=0, xanchor="left") if title else None,
                      plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", hoverlabel=dict(font_size=13),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None))
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickformat=xfmt, title=xtitle)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickformat=yfmt, title=ytitle)
    return fig


def _price_line(fig, price, horizontal=False):
    kw = dict(line=dict(color=INK, width=2, dash="dash"),
              annotation=dict(text=f"Price {price:.2f}", font=dict(color=INK, size=12)))
    if horizontal:
        fig.add_hline(y=price, annotation_position="top right", **kw)
    else:
        fig.add_vline(x=price, annotation_position="top", **kw)


def football_field(price, ranges: dict):
    """ranges: {label: (low, high)}, drawn top to bottom in the order given."""
    labels = list(ranges)[::-1]
    lows = [ranges[k][0] for k in labels]
    highs = [ranges[k][1] for k in labels]
    colors = [BLUE, ORANGE, AQUA][:len(labels)][::-1]
    fig = go.Figure(go.Bar(
        y=labels, x=[h - l for l, h in zip(lows, highs)], base=lows, orientation="h", marker_color=colors,
        marker_line_width=0, width=0.5, customdata=np.c_[lows, highs],
        hovertemplate="%{y}<br>%{customdata[0]:.2f} to %{customdata[1]:.2f} per share<extra></extra>"))
    for y, lo, hi in zip(labels, lows, highs):  # direct labels at each end, in ink
        fig.add_annotation(x=lo, y=y, text=f"{lo:.0f}", showarrow=False, xanchor="right", xshift=-4,
                           font=dict(color=INK, size=12))
        fig.add_annotation(x=hi, y=y, text=f"{hi:.0f}", showarrow=False, xanchor="left", xshift=4,
                           font=dict(color=INK, size=12))
    _price_line(fig, price)
    lo_all, hi_all = min(lows + [price]), max(highs + [price])
    pad = (hi_all - lo_all) * 0.12
    fig.update_xaxes(range=[lo_all - pad, hi_all + pad])
    _style(fig, height=300, xtitle="Value per share", xfmt=".0f")
    fig.update_layout(margin=dict(t=34))  # room for the price label above the plot
    return fig


def value_curve(curve, price, implied=None, chosen=None, chosen_value=None):
    """curve: Series of value per share indexed by constant 5-year growth rate."""
    fig = go.Figure(go.Scatter(x=curve.index, y=curve.values, mode="lines", line=dict(color=BLUE, width=2),
                               name="DCF value", hovertemplate="Growth %{x:.1%} a year<br>Value %{y:.2f}<extra></extra>"))
    _price_line(fig, price, horizontal=True)
    if implied is not None and not np.isnan(implied):
        fig.add_trace(go.Scatter(x=[implied], y=[price], mode="markers+text", name="Market-implied",
                                 marker=dict(color=INK, size=10, line=dict(color="#ffffff", width=2)),
                                 text=[f"Market implies {implied:.1%}"], textposition="bottom right",
                                 textfont=dict(color=INK), hovertemplate="Market-implied growth %{x:.1%}<extra></extra>"))
    if chosen is not None:
        fig.add_trace(go.Scatter(x=[chosen], y=[chosen_value], mode="markers+text", name="Your view",
                                 marker=dict(color=ORANGE, size=12, line=dict(color="#ffffff", width=2)),
                                 text=[f"Your view: {chosen:.1%} a year, worth {chosen_value:.2f}"], textposition="top left",
                                 textfont=dict(color=INK), hovertemplate="Your growth %{x:.1%}<br>Value %{y:.2f}<extra></extra>"))
    fig.update_layout(showlegend=False)
    return _style(fig, height=360, xfmt=".0%", yfmt=".0f", xtitle="Free cash flow growth a year, years 1-5",
                  ytitle="Value per share")


def sensitivity_heatmap(sens, price):
    z = sens.values.astype(float)
    span = max(abs(z.max() - price), abs(z.min() - price), 1e-9)
    fig = go.Figure(go.Heatmap(
        z=z, x=list(sens.columns), y=list(sens.index), colorscale=DIVERGING, zmin=price - span, zmax=price + span,
        text=np.round(z, 1), texttemplate="%{text}", textfont=dict(color=INK, size=13), showscale=False, xgap=2, ygap=2,
        hovertemplate="WACC %{y}, growth after year 5 %{x}<br>Value %{z:.2f}<extra></extra>"))
    _style(fig, height=260, xtitle="Growth after year 5", ytitle="WACC")
    fig.update_xaxes(type="category", showgrid=False)
    fig.update_yaxes(type="category", autorange="reversed", showgrid=False)
    return fig


def price_history(hist):
    fig = go.Figure()
    for s, name, color, width in ((hist, "Price", BLUE, 2), (hist.rolling(50).mean(), "50-day average", ORANGE, 1.5),
                                  (hist.rolling(200).mean(), "200-day average", AQUA, 1.5)):
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines", line=dict(color=color, width=width),
                                 hovertemplate="%{x|%b %d, %Y}<br>" + name + " %{y:.2f}<extra></extra>"))
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(rangeselector=dict(buttons=[dict(count=6, label="6M", step="month", stepmode="backward"),
                                                 dict(count=1, label="1Y", step="year", stepmode="backward"),
                                                 dict(count=3, label="3Y", step="year", stepmode="backward"),
                                                 dict(step="all", label="5Y")]))
    _style(fig, height=380, yfmt=".0f", ytitle="Price")
    fig.update_layout(legend=dict(x=1, xanchor="right"))  # keep clear of the range buttons on the left
    return fig


def mc_histogram(values, price):
    lo, hi = np.percentile(values, [0.5, 99.5])
    shown = values[(values >= lo) & (values <= hi)]
    fig = go.Figure(go.Histogram(x=shown, nbinsx=60, marker=dict(color=BLUE, line=dict(color="#ffffff", width=1)),
                                 hovertemplate="Value %{x}<br>%{y} simulations<extra></extra>", name="Simulations"))
    _price_line(fig, price)
    med = float(np.median(values))
    fig.add_vline(x=med, line=dict(color=INK_2, width=1.5),
                  annotation=dict(text=f"Median {med:.2f}", font=dict(color=INK_2, size=12)),
                  annotation_position="top right")
    fig.update_layout(showlegend=False, bargap=0)
    _style(fig, height=340, xfmt=".0f", xtitle="Simulated value per share (middle 99% shown)", ytitle="Simulations")
    fig.update_layout(margin=dict(t=34))  # room for the price and median labels
    return fig
