// Encerramento: o código do verificador (ou a desistência confirmada) abre a explicação.
import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { api, ApiError, type Debrief, type DebriefRequest } from "../api/client";
import { Markdown } from "../components/Markdown";
import { Page } from "../components/Page";
import { strings } from "../strings";

const headingClass = "mb-3 mt-10 text-lg font-bold text-accent";
const secondaryButton = "tap rounded-token border border-line px-4 py-2 font-code text-sm";

function Explanation({ debrief }: { debrief: Debrief }) {
  return (
    <article>
      <p role="status" className="border-l-4 border-accent pl-3">{debrief.solved ? strings.solved : strings.gaveUp}</p>
      <h2 className={headingClass}>{strings.explanation}</h2>
      <Markdown>{debrief.explanation}</Markdown>
      <h2 className={headingClass}>{strings.timeline}</h2>
      <ol>
        {debrief.timeline.map((moment) => (
          <li key={moment.time} className="grid gap-x-4 border-t border-line py-2 sm:grid-cols-[9rem_1fr]">
            <span className="font-code text-sm text-muted">{moment.time}</span>
            <span>{moment.text}</span>
          </li>
        ))}
      </ol>
      <h2 className={headingClass}>{strings.fixes}</h2>
      {debrief.fixes.map((fix) => (
        <section key={fix.title} className="border-t border-line py-4">
          <h3 className="font-bold">{fix.title}</h3>
          <Markdown>{fix.text}</Markdown>
          <p className="mt-2 font-code text-xs text-muted">{strings.tradeoff}</p>
          <Markdown>{fix.tradeoff}</Markdown>
        </section>
      ))}
      <h2 className={headingClass}>{strings.shortcuts}</h2>
      {debrief.shortcuts.map((shortcut) => (
        <section key={shortcut.title} className="border-t border-line py-3">
          <h3 className="font-bold">{shortcut.title}</h3>
          <Markdown>{shortcut.text}</Markdown>
        </section>
      ))}
      <h2 className={headingClass}>{strings.review}</h2>
      <Markdown>{debrief.review}</Markdown>
    </article>
  );
}

function Gate({ missionId }: { missionId: string }) {
  const [code, setCode] = useState("");
  const [confirming, setConfirming] = useState(false);
  const debrief = useMutation({ mutationFn: (body: DebriefRequest) => api.debrief(missionId, body) });

  if (debrief.data) return <Explanation debrief={debrief.data} />;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.trim()) debrief.mutate({ code: code.trim() });
  }

  const error = debrief.error;
  const message = error instanceof ApiError && error.message ? error.message : strings.serverError;
  return (
    <>
      <p>{strings.closeText}</p>
      <form onSubmit={submit} className="mt-4">
        <label htmlFor="code" className="font-code text-sm">{strings.codeLabel}</label>
        <div className="mt-1 flex flex-wrap gap-2">
          <input
            id="code"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            maxLength={40}
            className="tap bg-surface rounded-token min-w-0 flex-1 basis-48 border border-line px-3 py-2 font-code"
          />
          <button
            type="submit"
            disabled={debrief.isPending || !code.trim()}
            className="tap rounded-token bg-accent px-4 py-2 font-code text-sm font-bold text-on-accent disabled:opacity-50"
          >
            {debrief.isPending ? strings.submitting : strings.submitCode}
          </button>
        </div>
      </form>
      {error && <p role="alert" className="mt-3 text-danger">{message}</p>}
      <div className="mt-12 border-t border-line pt-4">
        {confirming ? (
          <>
            <p>{strings.giveUpWarning}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className={`${secondaryButton} text-muted`} onClick={() => debrief.mutate({ give_up: true })}>
                {strings.giveUpConfirm}
              </button>
              <button type="button" className={secondaryButton} onClick={() => setConfirming(false)}>
                {strings.cancel}
              </button>
            </div>
          </>
        ) : (
          <button type="button" className={`${secondaryButton} text-muted`} onClick={() => setConfirming(true)}>
            {strings.giveUp}
          </button>
        )}
      </div>
    </>
  );
}

/** Rota `/missions/:id/debrief`. */
export function DebriefPage() {
  const { id = "" } = useParams();
  return (
    <Page back={{ to: `/missions/${id}`, label: strings.back }}>
      <h1 className="mb-4 text-3xl font-black">{strings.debriefTitle}</h1>
      {/* A chave zera o código digitado e a explicação ao trocar de missão. */}
      <Gate key={id} missionId={id} />
    </Page>
  );
}
