# ECHO-LINE - Dashboard de Maintenance Prédictive

## Design Guidelines

### Design References
- **Datadog**: Dark dashboard with vibrant metrics
- **Grafana**: Clean data visualization, dark theme
- **Style**: Industrial Dark Mode + Neon Accents + Data-Dense

### Color Palette
- Background: #0B1120 (Deep Navy)
- Surface: #111827 (Dark Gray)
- Card: #1F2937 (Charcoal)
- Border: #374151 (Gray Border)
- Primary: #3B82F6 (Blue - primary actions)
- Success: #10B981 (Green - healthy)
- Warning: #F59E0B (Amber - warning)
- Danger: #EF4444 (Red - critical)
- Info: #6366F1 (Indigo - info)
- Text Primary: #F9FAFB
- Text Secondary: #9CA3AF

### Typography
- Font: Inter (sans-serif)
- Headings: font-weight 700
- Body: font-weight 400

### Key Component Styles
- Cards: Dark charcoal bg, subtle border, 12px rounded
- Status badges: Colored pills with glow effect
- Charts: Vibrant line/area charts on dark background
- Health scores: Circular progress indicators

### Images to Generate
1. **hero-network-topology.jpg** - Dark futuristic network topology visualization with glowing nodes and connections, cyberpunk style
2. **bg-dashboard-pattern.jpg** - Abstract dark geometric pattern with subtle blue grid lines, tech background
3. **icon-predictive-ai.jpg** - AI brain neural network icon with blue glow, dark background
4. **bg-login-industrial.jpg** - Industrial server room with blue LED lights, dark moody atmosphere

---

## Development Tasks

### Files to Create (8 files max)

1. **src/pages/Login.tsx** - Login page with auth flow
2. **src/pages/Dashboard.tsx** - Main dashboard with KPIs, charts, alerts summary
3. **src/pages/Topology.tsx** - Interactive network topology visualization
4. **src/pages/Equipment.tsx** - Equipment list with health scores, risk scores, details
5. **src/pages/Alerts.tsx** - Alerts management with filters, severity levels
6. **src/pages/Maintenance.tsx** - Maintenance recommendations + Human-in-the-loop validation
7. **src/pages/MetricHistory.tsx** - Metric history charts with filters
8. **src/lib/types.ts** - TypeScript types and shared utilities

### Implementation Notes
- Use recharts for all charts (already available)
- Use web-sdk client for all data fetching
- Auth: client.auth.toLogin() for login, client.auth.me() for session check
- All data from backend entities (equipment, alerts, maintenance_recommendations, metric_history, network_connections)
- Dark theme throughout using Tailwind dark classes
- Responsive sidebar navigation
- Update App.tsx with all routes