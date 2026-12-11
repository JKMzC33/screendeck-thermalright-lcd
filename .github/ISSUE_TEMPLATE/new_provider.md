---
name: New data provider
about: Ask for (or propose) a new data source to show on the panel
title: "[provider] "
labels: provider
---

**Service or data source**
<!-- e.g. Home Assistant, Pi-hole, a UPS, a weather API, a CSV file. Link to its API docs. -->

**What should the panel show?**
<!-- The 3-5 values you care about, e.g. "power now in W, energy today in kWh". -->

**Can the generic `http` provider already do it?**
<!-- If the service has a JSON URL, try:
     {"type": "http", "name": "x", "url": "...", "path": "a.b", "headers": {...}}
     and describe what is missing. -->

**Access**
- Authentication: none / API key / token / login
- Local network or internet:
- Update rate you need (seconds):

**Example response** (optional, remove secrets)

```json
```

- [ ] I can test a draft implementation against a real instance.
