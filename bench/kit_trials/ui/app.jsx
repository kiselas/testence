import React from "react"
import {createRoot} from "react-dom/client"

const params = new URLSearchParams(location.search)
const kit = params.get("kit")
const result = document.getElementById("result")
let events = 0
function commit(text) {
  events++
  result.textContent = events !== 1 ? "duplicate" : params.has("stale") ? "stale" : text
}
const cities = ["Rome", "Riga", "Paris"]
if (kit === "mui") {
  const {default: Autocomplete} = await import("@mui/material/Autocomplete")
  const {default: TextField} = await import("@mui/material/TextField")
  createRoot(document.getElementById("app")).render(
    <Autocomplete options={cities} onChange={(_, city) => commit("City " + city)}
      renderInput={props => <TextField {...props} label="City" />} />
  )
} else if (kit === "antd") {
  const {default: Table} = await import("antd/es/table")
  const data = ["ORD-1", "ORD-11", "ORD-2"].map(key => ({key}))
  createRoot(document.getElementById("app")).render(
    <section role="region" aria-label="Orders">
      <Table pagination={false} dataSource={data} columns={[
        {title: "Order", dataIndex: "key", key: "key"},
        {title: "Action", key: "action", render: (_, row) =>
          <button onClick={() => commit("Opened " + row.key)}>Open</button>}
      ]} />
    </section>
  )
} else if (kit === "vue") {
  const {createApp, h, Teleport} = await import("vue")
  createApp({
    render: () => h(Teleport, {to: "body"}, ["Invoice", "Shipment"].map(name =>
      h("section", {role: "dialog", "aria-label": name}, ["Accept", "Review", "Reject"].map(label =>
        h("button", {onClick: () => commit(name + " " + label)}, label)))))
  }).mount("#app")
} else if (kit === "angular") {
  await import("zone.js")
  await import("@angular/compiler")
  await import("./node_modules/@angular/material/prebuilt-themes/indigo-pink.css")
  const {Component} = await import("@angular/core")
  const {bootstrapApplication} = await import("@angular/platform-browser")
  const {provideNoopAnimations} = await import("@angular/platform-browser/animations")
  const {MatSelectModule} = await import("@angular/material/select")
  class Demo { submit(name, value) {commit(name + " " + value)} }
  Component({
    selector: "#app", standalone: true, imports: [MatSelectModule],
    template: ["Origin", "Destination"].map(name =>
      `<mat-select aria-label="${name}" placeholder="${name}" (selectionChange)="submit('${name}', $event.value)">
        ${cities.map(c => `<mat-option value="${c}">${c}</mat-option>`).join("")}
      </mat-select>`).join("")
  })(Demo)
  await bootstrapApplication(Demo, {providers: [provideNoopAnimations()]})
}
