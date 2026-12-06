"""Trusted worker run only by kicad_adapter in the installed KiCad Python runtime."""

import json, sys
from pathlib import Path
import pcbnew as pcb


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if "native_document" in data:
        native = data["native_document"]
        board = pcb.LoadBoard(sys.argv[2])
        current = native_connectivity(board)
        if native is not None and native != current:
            raise ValueError("KiCad document changes the shared footprint, pad or net mapping.")
        print(json.dumps({
            "version": pcb.GetBuildVersion(),
            "pad_nets": {
                ref + ":" + pad: net
                for ref, footprint in current["footprints"].items()
                for pad, net in footprint["pads"].items()
            },
            "copper_pads": copper_pads(board),
            "has_copper": bool(list(board.GetTracks()) or list(board.Zones())),
            "connectivity": current,
        }))
        return
    layout = data["layout"]
    board = pcb.BOARD()
    nets = {}
    pad_nets = {}
    if data.get("comparison"):
        return compare(*data["comparison"], Path(sys.argv[2]).parent)
    by_name = {}
    for index, net in enumerate(data["nets"], 1):
        name = "N" + str(index)
        native = pcb.NETINFO_ITEM(board, name)
        board.Add(native)
        by_name[name] = native
        for end in net["terminals"]:
            nets[(end["component"], end["pin"])] = native
    for placement in layout["placements"]:
        library, name = placement["footprint"].split(":")
        footprint = pcb.FootprintLoad(
            str(Path(data["libraries"]) / (library + ".pretty")), name
        )
        if footprint is None:
            raise ValueError("KiCad could not load the assigned footprint.")
        footprint.SetReference(placement["component"])
        footprint.SetValue(placement["footprint"])
        footprint.SetPosition(
            pcb.VECTOR2I(pcb.FromMM(placement["x_mm"]), pcb.FromMM(placement["y_mm"]))
        )
        footprint.SetOrientationDegrees(placement["rotation_deg"])
        board.Add(footprint)
        footprint.SetFPID(pcb.LIB_ID(library, name))
        available = {pad.GetNumber() for pad in footprint.Pads() if pad.GetNumber()}
        if available != set(placement["pads"].values()):
            raise ValueError(
                "Assigned footprint pad numbers do not exactly match terminal mapping."
            )
        for terminal, pad_number in placement["pads"].items():
            for pad in footprint.Pads():
                if pad.GetNumber() == pad_number:
                    pad.SetNet(nets[(placement["component"], terminal)])
    w, h = layout["width_mm"], layout["height_mm"]
    for (x1, y1), (x2, y2) in [
        ((0, 0), (w, 0)),
        ((w, 0), (w, h)),
        ((w, h), (0, h)),
        ((0, h), (0, 0)),
    ]:
        edge = pcb.PCB_SHAPE()
        edge.SetShape(pcb.SHAPE_T_SEGMENT)
        edge.SetLayer(pcb.Edge_Cuts)
        edge.SetStart(pcb.VECTOR2I(pcb.FromMM(x1), pcb.FromMM(y1)))
        edge.SetEnd(pcb.VECTOR2I(pcb.FromMM(x2), pcb.FromMM(y2)))
        edge.SetWidth(pcb.FromMM(0.05))
        board.Add(edge)
    for route in data.get("tracks", []):
        track = pcb.PCB_TRACK(board)
        track.SetStart(pcb.VECTOR2I(*route["start_nm"]))
        track.SetEnd(pcb.VECTOR2I(*route["end_nm"]))
        track.SetWidth(route["width_nm"])
        track.SetLayer(pcb.F_Cu if route["layer"] == "F.Cu" else pcb.B_Cu)
        track.SetNet(by_name[route["net"]])
        board.Add(track)
    if not pcb.SaveBoard(sys.argv[2], board):
        raise RuntimeError("KiCad failed to save the generated board.")
    # Reopen actual emitted data to verify connectivity survived serialization.
    reopened = pcb.LoadBoard(sys.argv[2])
    for footprint in reopened.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNumber():
                pad_nets[footprint.GetReference() + ":" + pad.GetNumber()] = (
                    pad.GetNetname()
                )
    expected = {
        p["component"] + ":" + pad: nets[(p["component"], terminal)].GetNetname()
        for p in layout["placements"]
        for terminal, pad in p["pads"].items()
    }
    if pad_nets != expected:
        raise RuntimeError(
            "KiCad round-trip pad/net mapping differs from the canonical circuit."
        )
    if sorted(map(track_key, read_tracks(reopened))) != sorted(
        map(track_key, data.get("tracks", []))
    ):
        raise RuntimeError("KiCad round-trip routing differs from the linked geometry.")
    print(
        json.dumps(
            {
                "version": pcb.GetBuildVersion(),
                "pad_nets": pad_nets,
                "copper_pads": copper_pads(reopened),
            }
        )
    )


def native_connectivity(board):
    footprints = {}
    for footprint in board.GetFootprints():
        ref = footprint.GetReference()
        if ref in footprints:
            raise ValueError("KiCad contains a duplicate engineering component reference.")
        pads = {}
        for pad in footprint.Pads():
            number, net = pad.GetNumber(), pad.GetNetname()
            if not number:
                if net:
                    raise ValueError("An unmapped KiCad pad is connected to a net.")
                continue
            if number in pads and pads[number] != net:
                raise ValueError("Duplicate KiCad pad numbers have inconsistent nets.")
            pads[number] = net
        item = footprint.GetFPID()
        footprints[ref] = {"library": f"{item.GetLibNickname()}:{item.GetLibItemName()}", "pads": pads}
    nets = sorted(str(name) for name in board.GetNetsByName().keys() if name)
    copper = [
        *board.GetTracks(),
        *(zone for zone in board.Zones()
          if zone.IsOnCopperLayer() and not zone.GetIsRuleArea()),
    ]
    if any(item.GetNetname() not in nets for item in copper):
        raise ValueError("KiCad copper must use a declared project net.")
    return {"footprints": footprints, "nets": nets}


def copper_pads(board):
    result = []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if not pad.GetNumber():
                continue
            for layer in (pcb.F_Cu, pcb.B_Cu):
                if not pad.IsOnLayer(layer):
                    continue
                polygons = pcb.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(
                    polygons, layer, 0, pcb.FromMM(0.01), pcb.ERROR_INSIDE
                )
                outlines = []
                for index in range(polygons.OutlineCount()):
                    polygon = polygons.COutline(index)
                    outlines.append(
                        [
                            [polygon.CPoint(i).x, polygon.CPoint(i).y]
                            for i in range(polygon.PointCount())
                        ]
                    )
                position = pad.GetPosition()
                result.append(
                    {
                        "component": footprint.GetReference(),
                        "pad": pad.GetNumber(),
                        "net": pad.GetNetname(),
                        "layer": board.GetLayerName(layer),
                        "center_nm": [position.x, position.y],
                        "outlines_nm": outlines,
                    }
                )
    return sorted(
        result, key=lambda item: (item["component"], item["pad"], item["layer"])
    )


def track_key(track):
    return json.dumps(track, sort_keys=True)


def read_tracks(board):
    tracks = []
    for track in board.GetTracks():
        if (
            track.GetClass() != "PCB_TRACK"
            or track.GetLayer() not in (pcb.F_Cu, pcb.B_Cu)
            or track.IsLocked()
        ):
            raise ValueError(
                "Only unlocked straight outer-layer tracks can be synchronized."
            )
        start, end = track.GetStart(), track.GetEnd()
        points = sorted(([start.x, start.y], [end.x, end.y]))
        if track.GetWidth() <= 0 or points[0] == points[1]:
            raise ValueError("KiCad routing contains a degenerate track.")
        tracks.append(
            {
                "net": track.GetNetname(),
                "layer": board.GetLayerName(track.GetLayer()),
                "start_nm": points[0],
                "end_nm": points[1],
                "width_nm": track.GetWidth(),
            }
        )
    return sorted(tracks, key=track_key)


def compare(original_path, edited_path, folder):
    original, edited = map(pcb.LoadBoard, (original_path, edited_path))
    tracks = read_tracks(edited)
    for board, name in ((original, "baseline"), (edited, "edited")):
        for track in list(board.GetTracks()):
            board.Remove(track)
        if not pcb.SaveBoard(str(folder / (name + "-without-tracks.kicad_pcb")), board):
            raise RuntimeError(
                "Could not normalize the KiCad board for synchronization."
            )
    if (folder / "baseline-without-tracks.kicad_pcb").read_bytes() != (
        folder / "edited-without-tracks.kicad_pcb"
    ).read_bytes():
        raise ValueError(
            "KiCad synchronization conflict: the edit changes more than supported track geometry."
        )
    print(json.dumps({"tracks": tracks}))


if __name__ == "__main__":
    main()
