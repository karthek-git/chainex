import { ChatPanel } from "../chat/ChatPanel";
import { PlanPanel } from "./PlanPanel";

/** Home page: the plan on the left, the conversation on the right, so a proposal's effect is visible beside it. */
export function WorkspacePage() {
  return (
    <div className="workspace">
      <PlanPanel />
      <ChatPanel />
    </div>
  );
}
