// Tela inicial do módulo: as missões.
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { Page } from "../components/Page";
import { LoadError, Loading } from "../components/Status";
import { strings } from "../strings";

/** Rota `/`. */
export function HomePage() {
  const missions = useQuery({ queryKey: ["missions"], queryFn: api.missions });
  return (
    <Page>
      <h1 className="text-3xl font-black">{strings.title}</h1>
      <p className="mt-3 text-muted">{strings.intro}</p>
      <p className="mt-2 text-muted">{strings.howItWorks}</p>
      <h2 className="mb-2 mt-10 text-sm font-bold text-accent">{strings.allMissions}</h2>
      {missions.isPending && <Loading />}
      {missions.isError && <LoadError error={missions.error} retry={() => missions.refetch()} />}
      <ul>
        {missions.data?.map((mission) => (
          <li key={mission.id} className="border-t border-line py-5">
            <h3 className="text-xl font-bold">{mission.title}</h3>
            <p className="mt-1 font-code text-xs text-muted">
              {strings.difficulty[mission.difficulty]} · {strings.duration(...mission.minutes)}
            </p>
            <p className="mt-2">{mission.summary}</p>
            <Link
              to={`/missions/${mission.id}`}
              className="tap mt-3 inline-flex items-center rounded-token bg-accent px-4 py-2 font-code text-sm font-bold text-on-accent"
            >
              {strings.open}
            </Link>
          </li>
        ))}
      </ul>
    </Page>
  );
}
