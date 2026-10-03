"use client";

import type { ReactNode } from "react";
import type { Layer, Project, Zone } from "@/lib/types";
import { InfoTab } from "./inspector/InfoTab";
import { ReportTab } from "./inspector/ReportTab";
import type { DraftControls, ReportControls, Tab, ViewControls, ZoneControls } from "./inspector/shared";
import { VisualTab } from "./inspector/VisualTab";
import { ZonesTab } from "./inspector/ZonesTab";

export type { DraftControls, ReportControls, Tab, ViewControls, ZoneControls } from "./inspector/shared";

const TABS: ReadonlyArray<readonly [Tab, string]> = [
  ["visual", "Visual"],
  ["anotaciones", "Anotaciones"],
  ["info", "Info"],
  ["cultivo", "Cultivo"],
  ["reporte", "Informe"],
];

export function Inspector(props: {
  tab: Tab;
  setTab: (t: Tab) => void;
  project: Project;
  layers: Layer[];
  zones: Zone[];
  view: ViewControls;
  zoneControls: ZoneControls;
  draft: DraftControls;
  report: ReportControls;
  onFlightDate: (iso: string | null) => void;
  cultivoPanel: ReactNode;
  busy: boolean;
  canEdit: boolean;
}) {
  return (
    <aside className="flex h-full min-h-0 w-full flex-col border-l border-ink-700 bg-ink-850">
      <div className="flex border-b border-ink-700 text-[11px] uppercase tracking-wide">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            onClick={() => props.setTab(id)}
            className={`flex-1 py-2.5 ${props.tab === id ? "border-b-2 border-white text-white" : "text-zinc-500"}`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto p-3 text-sm">
        {props.tab === "visual" && (
          <VisualTab
            layers={props.layers}
            view={props.view}
            zones={props.zoneControls}
            canEdit={props.canEdit}
            busy={props.busy}
          />
        )}
        {props.tab === "anotaciones" && (
          <ZonesTab
            layers={props.layers}
            zones={props.zones}
            controls={props.zoneControls}
            draft={props.draft}
            canEdit={props.canEdit}
          />
        )}
        {props.tab === "info" && (
          <InfoTab
            project={props.project}
            layers={props.layers}
            zones={props.zones}
            histogram={props.view.histogram}
            canEdit={props.canEdit}
            onFlightDate={props.onFlightDate}
          />
        )}
        {props.tab === "cultivo" && props.cultivoPanel}
        {props.tab === "reporte" && <ReportTab project={props.project} report={props.report} busy={props.busy} />}
      </div>
    </aside>
  );
}
