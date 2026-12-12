// Run pipeline: one run, step by step, with the stage kept on the server.
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useChrome } from "../App";
import { Spinner, useToast } from "../ui";
import { Bootstrap, Names, VirusReview } from "./Names";
import { Export } from "./Export";
import { Results } from "./Results";
import { Running } from "./Running";
import { Setup } from "./Setup";

export type RunState = { id: string; stage: string; context: string; several: boolean; run_job: string | null; review_job: string | null };

const KEY = "viralift.run";

export function RunFlow({ parts, go }: { parts: string[]; go: (p: string) => void }) {
  const [run, setRun] = useState<RunState | null>(null);
  const [lost, setLost] = useState(false);
  const chrome = useChrome();
  const toast = useToast();

  const start = useCallback(async (body?: object) => {
    const fresh = await api.post<RunState>("/runs", body ?? {});
    localStorage.setItem(KEY, fresh.id);
    setRun(fresh);
    setLost(false);
    return fresh;
  }, []);

  useEffect(() => {
    const id = localStorage.getItem(KEY);
    if (!id) {
      start();
      return;
    }
    api
      .get<RunState>(`/runs/${id}`)
      .then(setRun)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) {
          setLost(true);
          start();
        } else toast(e.message, "e");
      });
  }, [start, toast]);

  // A crawler file sent here: start a fresh run with it as the query.
  useEffect(() => {
    const pending = sessionStorage.getItem("viralift.crawler_file");
    if (pending) {
      sessionStorage.removeItem("viralift.crawler_file");
      start({ crawler_file: pending }).then(() => go("run"));
    }
  }, [start, go]);

  const step = !run ? 1 : run.stage === "setup" ? 1 : ["virus", "bootstrap", "names"].includes(run.stage) ? 2 : 3;
  useEffect(() => {
    chrome({ context: run?.context ?? "", step });
  }, [run?.context, step, chrome]);

  if (!run) {
    return (
      <main className="wrap">
        <p className="s">
          <Spinner /> Starting…
        </p>
      </main>
    );
  }

  const onState = (s: RunState) => {
    setRun(s);
    window.scrollTo({ top: 0 });
  };
  const newRun = async () => {
    const old = run.id;
    await start();
    api.del(`/runs/${old}`).catch(() => {});
    go("run");
  };

  const sub = parts[1];
  switch (run.stage) {
    case "setup":
      return <Setup run={run} onState={onState} lost={lost} go={go} />;
    case "virus":
      return <VirusReview run={run} onState={onState} />;
    case "bootstrap":
      return <Bootstrap run={run} onState={onState} />;
    case "names":
      return <Names run={run} onState={onState} />;
    case "running":
      return <Running run={run} onState={onState} go={go} />;
    case "results":
      if (sub === "export") return <Export run={run} go={go} />;
      // #/run/results/<record>/<gene> (and the old #/run/record/…) open that record under the matrix.
      return (
        <Results
          run={run}
          go={go}
          onNew={newRun}
          onState={onState}
          initial={(sub === "results" || sub === "record") && parts[2] ? { record: parts[2], gene: parts[3] } : undefined}
        />
      );
    default:
      return null;
  }
}
