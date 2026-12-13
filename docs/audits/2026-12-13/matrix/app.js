// Entirely local. Both runtimes must propagate an input event through state.
const params = new URLSearchParams(location.search)
const framework = params.get("framework")
const commit = value => "Saved " + (params.has("stale") ? "initial" : value)
if (framework === "vue") {
  const {createApp, h, ref} = await import("vue")
  createApp({
    setup() {
      const value = ref("initial"), result = ref("")
      return () => [
        h("input", {"aria-label": "Name", value: value.value,
          onInput: event => {value.value = event.target.value}}),
        h("button", {onClick: () => {result.value = commit(value.value)}}, "Save"),
        h("output", result.value)
      ]
    }
  }).mount("audit-form")
} else if (framework === "angular") {
  await import("zone.js")
  await import("@angular/compiler")
  const {Component} = await import("@angular/core")
  const {bootstrapApplication} = await import("@angular/platform-browser")
  class Form {
    value = "initial"
    result = ""
    save() { this.result = commit(this.value) }
  }
  Component({
    selector: "audit-form",
    standalone: true,
    template: `<input aria-label="Name" [value]="value" (input)="value=$event.target.value">
      <button (click)="save()">Save</button><output>{{result}}</output>`
  })(Form)
  await bootstrapApplication(Form)
}
