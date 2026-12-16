// Tela de partida perdida (404 de sessão): limpa o que estava salvo e oferece recomeçar.
import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { clearSession } from "../lib/storage";
import { Button } from "./Feedback";

/** Ao montar, apaga a sessão salva (e os artefatos abertos dela) ; o botão volta ao início. */
export function SessionLost() {
  const navigate = useNavigate();

  useEffect(() => {
    clearSession();
  }, []);

  return (
    <div role="alert" className="mx-auto mt-8 max-w-lg rounded-token border border-warn bg-warn-soft p-6 text-center">
      <h1 className="font-code text-xl font-bold">Partida não encontrada</h1>
      <p className="mt-2 text-sm">Esse plantão não existe mais no servidor (pode ter expirado). Seu progresso salvo foi limpo.</p>
      <Button className="mt-4" onClick={() => navigate("/", { replace: true })}>Recomeçar</Button>
    </div>
  );
}
