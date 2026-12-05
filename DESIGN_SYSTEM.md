# AgentWeather design system

AgentWeather is an Islamabad forecast and verification dashboard. Its identity comes from the existing dark navy gradient, blue card surfaces, cool white text, and muted blue captions. The theme keeps these colors and assigns consistent roles to the controls, tables, and charts that previously inherited separate defaults.

## Brand and implementation

- Put the forecast hour, provenance, and units beside the value. Treat observations, modeled references, forecasts, and experiments as distinct scientific concepts.
- Use the same visual hierarchy across Overview, 24-hour forecast, Agent activity, Analytics, Explainability, Monitoring, and System logs.
- Keep navigation and controls native to Streamlit. Use more emphasis for active filters, present hazards, and unavailable data.
- Use [the Streamlit theme](.streamlit/config.toml) for native widgets and base colors, [the theme module](dashboard/components/theme.py) for shared palettes, and [the stylesheet](dashboard/styles/theme.css) for responsive layout and component details. Start Streamlit from the repository root so it reads the project configuration.

## Palette and surfaces

| Role | HEX | Use |
|---|---|---|
| Page | `#101924` | Application canvas and native grid body |
| Masthead | `#101C2D` | Top of the page gradient, header, tab strip and hover labels |
| Surface | `#192B43` | Cards, expanders, inputs, table headers, chart paper and chart plot area |
| Hover surface | `#233A54` | Tab and expander hover |
| Body text | `#E7F0FF` | Labels, values in tables and long-form content |
| Strong text | `#F0F5FF` | Metric values and hover labels |
| Muted text | `#AFC5DF` | Captions, context, provenance and secondary labels |
| Border and chart grid | `#28415E` | Dividers, neutral borders and Plotly gridlines |
| Control outline | `#728AA5` | Outlines for dropdowns, text fields and secondary buttons. A 55% muted text and 45% border blend |
| Action and focus | `#78DEEA` | Selected controls, focus outlines and links |
| Info | `#86C7FF` | Preview, availability, and negative SHAP contribution series |
| Success | `#79DCC2` | Positive status and forest comparison series |
| Warning and stale | `#FFD17C` | Attention and positive SHAP contribution series |
| Error | `#FF9AA5` | Failed or unavailable operations requiring attention |
| Critical | `#F4ACE1` | Highest severity labels with an explicit textual status |

Use a 145° gradient from masthead to page navy, completing at 65% of the app surface. Use the navy tokens for native grids and controls. Assign semantic accents to status labels and indicators.

## Typography and hierarchy

Native Streamlit uses its bundled sans-serif family. Charts and custom components use Source Sans 3, Source Sans Pro, system UI, then sans-serif. Body copy measures 16 px, weight 400, and line height 1.5. Use one page title at 36 px and weight 700. Section headings use 24 px/700, subsection headings 20 px/650, and subordinate headings 18 px/650, 16 px/600, and 14 px/600. Target a heading line height near 1.2. Captions and input labels use 14 px, with medium emphasis for actionable labels. Metric values range from 22 px to 30 px, weight 700, line height 1.2, with tabular digits. Chart titles use 18 px/650, axes and hover labels use 14 px, and legends use 13 px.

## Spacing, borders, and cards

Use a 4, 8, 12, 16, 24, 32, 48 px spacing scale. Desktop page padding is 32 px horizontally and 48 px at the top and bottom. Use 16 px card padding and 8–12 px between related elements within controls. Use 1 px neutral borders, 14 px radius for card and expander surfaces, and 8 px radius for controls, grids, badges and buttons. Interactive fields and secondary buttons use the control outline token. Focus uses a visible 2 px cyan outline with a 2 px offset. Scrollable tabs draw the ring inside the tab to keep it visible at the edge of the strip. Native overview cards show the metric label, the first forecast hour's value and unit, and the AQI text label where applicable. Use `metric_cards` for the overview row.

## Tables and formatting

- Use the shared `data_table` component for native sorting, scrollable widths, the navy header, 36 px data rows, and consistent timestamps and numbers. Supply a descriptive table key for its accessible name. Show an explicit label for time columns and use headings that state units.
- Display date and time in Asia/Karachi, using day, short month, four-digit year and 24-hour clock. Add PKT in the column or section label where it is helpful. Source timestamps stay UTC. Format forecast quantities to one decimal under units such as °C, %, mm, km/h, and degrees. Default metric scores use three decimals. Show ratios such as precision and recall using percent formatting. Preserve missing values and exact underlying data.
- Keep filters and tables near the values they control. Preserve chart-linked tabular access whenever it helps a reader compare exact values. Keep wide tables scrollable on smaller screens.

## Buttons, inputs, navigation, and expanders

- Use the native primary button for the central action, with a cyan fill, dark navy text, and weight 700. Use the native secondary style for downloads and supporting actions, with navy fill and a visible border. Use 8 px corners and 44 px minimum button height. Hover must preserve readable text. Focus uses the shared outline. Disabled controls keep the native disabled state.
- Use native selectboxes, sliders and inputs with a visible label, navy surface, 1 px border, and 8 px corner radius. Keep option text readable at the viewport's width. Use units in the label or option. The native selected state and focus use the shared accent.
- Keep the seven native tabs in the documented order. Use muted labels, cyan selection text plus the native active indicator, a navy strip and horizontal scrolling where needed. Preserve native keyboard navigation and semantic tab roles.
- Use a short, descriptive native expander label. Give the summary a 44 px target, use the 14 px navy panel, and retain the native chevron and expanded state. Preserve the page heading hierarchy within expandable content.
- Use the existing weather mark for the page icon and native icons at 16 px inline or 20 px for controls. Larger standalone visual marks may use 24 px. Use a text label or an accessible name for icon-only actions.

## Plotly charts and metric colors

Use `make_plot` and `plot` for Plotly Express or `PLOT_THEME` with `plot` for graph objects. Use the navy surface for plot paper, axes and polar charts. Use the border token for gridlines and show axis labels, units and readable hover details. Use a line for time series, bars for accumulations, and separate markers for circular direction. Use symbols or dashes together with color for model comparisons. Keep the modebar responsive and use the shared fonts, legend and theme. Historical EDA views rebuild visualizations from the existing reference exports and provide downloads of the original charts.

| Weather series | Color |
|---|---|
| Temperature | `#F5A96D` |
| Modeled US AQI | `#68CCB5` |
| Total precipitation and liquid rain | `#69A9F0` |
| Rain probability | `#78DEEA` |
| Relative humidity | `#A2CCF4` |
| UV Index | `#F4C876` |
| Wind speed | `#A6B5FB` |
| Wind direction | `#C5A8F7` |

The daily profile uses muted blue, SARIMAX uses UV gold, the forest uses success mint, and LSTM uses wind direction lavender. The existing AQI chart bands remain `#218C74`, `#D1AD52`, `#E08A4D`, `#B04649`, `#7147A8`, and `#8C293C` at 18% opacity. They follow breaks at 51, 101, 151, 201, and 301; status names accompany the bands where AQI is summarized.

## Status, responsive layout, and accessibility

- Use the native spinner during retrieval. An empty state names the absent output and the condition that makes it available. A failure state uses a brief redacted error. Stale or upcoming issues show a textual warning or preview alongside their issuance time. Use labeled alerts and maintain the distinction between project advisories and official notices.
- Above 1024 px, present the overview card row and wide charts. At and below 1024 px, wrap the cards and reduce horizontal padding to 24 px. At and below 640 px, use 16 px side padding, allow cards to wrap one or two per line, and keep the tab strip and grids horizontally scrollable. Figure widths follow their container, and legends can wrap.
- Target WCAG 2.2 AA text contrast of 4.5:1 for standard text and 3:1 for large text. Interactive boundaries and focus outlines target 3:1 against adjacent navy surfaces. Pair status colors and series colors with text, shapes or line styles. Keep visible keyboard focus and honor reduced-motion preferences. Use readable zoomable text and retain native keyboard and assistive-technology semantics. [WCAG contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)

## Reusable components and change review

| Resource | Responsibility |
|---|---|
| [Native theme](.streamlit/config.toml) | Native controls, typography, borders, and table surfaces |
| [Theme module](dashboard/components/theme.py) | Role tokens, scientific series colors, badges and status helpers |
| [Stylesheet](dashboard/styles/theme.css) | Responsive spacing, card geometry, focus, and native component refinements |
| [Cards](dashboard/components/cards.py) | Identical metric card structure and readable AQI tags |
| [Tables](dashboard/components/tables.py) | Native tables with shared timestamps, units, and precision |
| [Charts](dashboard/components/charts.py) | Plotly theme, metric series colors, and rendering |
| [Historical charts](dashboard/components/eda.py) | Themed historical views and original chart downloads |

Update this document and its shared implementation before introducing a new pattern. Inspect all affected tabs, check keyboard use and responsiveness where browser access is available, run dashboard tests, and verify that values and provenance match the existing data.
