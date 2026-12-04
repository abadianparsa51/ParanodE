import QtQuick
import QtQuick.Controls.Basic

Flickable {
    id: store
    required property QtObject bridge
    contentWidth: width
    contentHeight: body.implicitHeight
    clip: true
    readonly property var catalog: bridge.packages
    readonly property var packages: catalog.packages || []
    readonly property var selected: packages[selection.currentIndex] || ({})
    Column {
        id: body
        width: store.width
        spacing: 10
        Text {
            text: "Offline bundles  ·  " + (store.catalog.target || "")
            color: Design.accent
            font.family: Design.fontFamily
        }
        Row {
            spacing: 6
            StudioSelect { id: bundles; width: Math.min(290, body.width * 0.43); model: store.catalog.bundles || [] }
            StudioButton { text: "Import"; enabled: bundles.currentIndex >= 0; onClicked: bridge.importPackageBundle(bundles.currentText) }
            StudioButton { text: "Refresh"; onClicked: bridge.refreshPackages() }
        }
        Text {
            visible: !bundles.count
            text: "Place signed .paopkg files in engineering-packages/inbox in this workspace."
            width: parent.width; wrapMode: Text.Wrap; color: Design.muted
        }
        StudioSelect {
            id: selection; objectName: "packageSelection"; width: parent.width
            model: store.packages.map(p => p.id + "  " + p.version + (p.active ? "  ·  active" : ""))
        }
        Text {
            width: parent.width; wrapMode: Text.WrapAnywhere; color: Design.muted; textFormat: Text.PlainText
            text: store.selected.id ? [
                store.selected.kind + "  ·  " + store.selected.license + "  ·  " + store.selected.targets.join(", "),
                "Source  " + store.selected.source, "Publisher  " + store.selected.signer,
                "Package digest  " + store.selected.digest,
                "Dependencies  " + (Object.entries(store.selected.dependencies).map(([k,v]) => k+"@"+v).join(", ") || "none"),
                "Memory  " + store.selected.memory_mib + " MiB    Payload  " + store.selected.bytes + " bytes"
            ].join("\n") : "No packages have been imported."
        }
        Flow {
            width: parent.width; spacing: 6
            StudioButton { text: "Install"; enabled: !!store.selected.id && !store.selected.active
                onClicked: bridge.changePackage("install",store.selected.id,store.selected.version) }
            StudioButton { text: "Remove"; enabled: !!store.selected.active && store.catalog.roots[store.selected.id] === store.selected.version
                onClicked: bridge.changePackage("remove",store.selected.id,"") }
            StudioButton { text: "Rollback"; enabled: !!store.catalog.canRollback; onClicked: bridge.changePackage("rollback","","") }
        }
        Text {
            width: parent.width; wrapMode: Text.Wrap; color: Design.muted; textFormat: Text.PlainText
            text: "Installation profiles\n" + (store.catalog.profiles || []).map(p => p +
                (store.packages.some(r => r.id === p && r.active) ? "  ·  active" :
                store.packages.some(r => r.id === p) ? "  ·  in catalog" : "  ·  bundle required")).join("\n")
        }
        Text {
            visible: store.selected.kind === "extension"
            text: "Requested for this project  " + (store.selected.permissions || []).join(", ")
            color: Design.accent
        }
        Flow {
            width: parent.width; spacing: 6
            visible: store.selected.kind === "extension" && !!store.selected.active
            StudioButton { text: "Grant permission"; onClicked: bridge.packagePermission(store.selected.id,store.selected.digest,store.selected.permissions,true) }
            StudioButton { text: "Revoke"; onClicked: bridge.packagePermission(store.selected.id,store.selected.digest,store.selected.permissions,false) }
            StudioButton { text: "Run"; onClicked: bridge.runExtension(store.selected.id,store.selected.digest) }
        }
        Text {
            width: parent.width; color: Design.muted; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere
            text: bridge.error.message || (bridge.results.extension ?
                  JSON.stringify(bridge.results.extension.evidence.output) : bridge.status)
        }
    }
}
