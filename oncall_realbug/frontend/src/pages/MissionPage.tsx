// Uma missão: a história, o que precisa ter, o passo a passo e as regras.
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type MissionDetail } from "../api/client";
import { Command } from "../components/Command";
import { InlineMarkdown, Markdown } from "../components/Markdown";
import { Page } from "../components/Page";
import { LoadError, Loading } from "../components/Status";
import { strings } from "../strings";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="mb-3 text-lg font-bold text-accent">{title}</h2>
      {children}
    </section>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="list-disc space-y-2 pl-5">
      {items.map((item) => (
        <li key={item}>
          <InlineMarkdown>{item}</InlineMarkdown>
        </li>
      ))}
    </ul>
  );
}

function Step({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li className="border-t border-line py-4">
      <h3 className="font-bold">{title}</h3>
      <div className="mt-1">{children}</div>
    </li>
  );
}

function Steps({ mission }: { mission: MissionDetail }) {
  const s = strings.steps;
  const url = `${window.location.origin}${api.downloadPath(mission.id)}`;
  const download = `curl -fsSL ${url} -o ${mission.archive_name} && tar -xzf ${mission.archive_name} && cd ${mission.folder_name}`;
  return (
    <ol className="list-none">
      <Step title={`1. ${s.download}`}>
        <p className="text-muted">{s.downloadText(mission.folder_name)}</p>
        <Command text={download} />
        <a href={api.downloadPath(mission.id)} download className="tap mt-1 inline-flex items-center text-sm text-accent underline">
          {s.downloadFile}
        </a>
        <p className="mt-1 text-muted">{s.cdReminder}</p>
      </Step>
      <Step title={`2. ${s.up}`}>
        <p className="text-muted">{s.upText}</p>
        <Command text="docker compose up --build -d" />
        <p className="mt-3 text-muted">{s.wait}</p>
        <Command text="docker compose ps" />
      </Step>
      <Step title={`3. ${s.central}`}>
        <p className="text-muted">{s.centralText(mission.ports.central, mission.ports.api)}</p>
        <a
          href={`http://localhost:${mission.ports.central}`}
          target="_blank"
          rel="noreferrer"
          className="tap inline-flex items-center text-sm text-accent underline"
        >
          {s.openCentral}
        </a>
        <p className="text-sm text-muted">{strings.portsNote}</p>
      </Step>
      <Step title={`4. ${s.investigate}`}>
        <p className="text-muted">{s.investigateText(mission.folder_name)}</p>
        <Command text="docker compose logs -f api worker" />
      </Step>
      <Step title={`5. ${s.apply}`}>
        <p className="text-muted">{s.applyText}</p>
        <Command text={mission.apply_command} />
      </Step>
      <Step title={`6. ${s.verify}`}>
        <p className="text-muted">{s.verifyText}</p>
        <Command text="docker compose run --rm verificador" />
      </Step>
      <Step title={`7. ${s.cleanup}`}>
        <p className="text-muted">{s.cleanupText}</p>
        <Command text="docker compose down -v" />
      </Step>
    </ol>
  );
}

/** Rota `/missions/:id`. */
export function MissionPage() {
  const { id = "" } = useParams();
  const query = useQuery({ queryKey: ["mission", id], queryFn: () => api.mission(id) });
  const mission = query.data;
  return (
    <Page back={{ to: "/", label: strings.allMissions }}>
      {query.isPending && <Loading />}
      {query.isError && <LoadError error={query.error} retry={() => query.refetch()} />}
      {mission && (
        <>
          <h1 className="text-3xl font-black">{mission.title}</h1>
          <p className="mt-1 font-code text-xs text-muted">
            {strings.difficulty[mission.difficulty]} · {strings.duration(...mission.minutes)}
          </p>
          <Section title={strings.story}>
            <Markdown>{mission.story}</Markdown>
          </Section>
          <Section title={strings.requirements}>
            <Bullets items={mission.requirements} />
          </Section>
          <Section title={strings.rules}>
            <Bullets items={mission.rules} />
          </Section>
          <Section title={strings.recovered}>
            <Bullets items={mission.recovered} />
          </Section>
          <Section title={strings.howToPlay}>
            <Steps mission={mission} />
          </Section>
          <Section title={strings.closeTitle}>
            <p>{strings.closeText}</p>
            <Link
              to={`/missions/${mission.id}/debrief`}
              className="tap mt-3 inline-flex items-center rounded-token bg-accent px-4 py-2 font-code text-sm font-bold text-on-accent"
            >
              {strings.openDebrief}
            </Link>
          </Section>
        </>
      )}
    </Page>
  );
}
