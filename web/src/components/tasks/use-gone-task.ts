import { useState } from "react";

type Seen = { id: string; title: string };

/**
 * The open task, if it was there a moment ago and has now disappeared: someone deleted it or gave
 * it to someone else. Lets the drawer say what just happened, under the task's own name, instead
 * of the vague text for an old link.
 */
export function useGoneTask(openId: string | null, task: Seen | undefined): Seen | undefined {
  const [seen, setSeen] = useState(task);
  if (task && (task.id !== seen?.id || task.title !== seen.title)) setSeen(task);
  return !task && seen?.id === openId ? seen : undefined;
}
