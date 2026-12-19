"use client";

import { PencilIcon, SendIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { ConfirmButton } from "@/components/confirm-button";
import { FormError } from "@/components/form-field";
import { TextArea } from "@/components/tasks/task-form";
import { Button } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useIsDemo } from "@/lib/auth/auth-provider";
import { whenLabel } from "@/lib/event-time";
import { olderPagesFirst } from "@/lib/paging";
import {
  type TaskComment,
  useAddComment,
  useComments,
  useDeleteComment,
  useEditComment,
} from "@/lib/queries/tasks";
import type { Team } from "@/lib/queries/teams";
import { canDeleteComment, canEditComment } from "@/lib/task-permissions";

type Props = {
  taskId: string;
  /** Only the caller's role matters here: planners may delete anyone's comment. */
  team: Pick<Team, "my_role">;
  userId: string;
  timeZone: string;
};

/**
 * The task's conversation: "Florist says 4 pm, not 3", "Need the van keys". Oldest first; a long
 * one loads its latest 50, with "Show earlier comments" above them.
 */
export function TaskComments({ taskId, team, userId, timeZone }: Props) {
  const comments = useComments(taskId);
  const list = comments.data ? olderPagesFirst(comments.data.pages) : undefined;
  const isDemo = useIsDemo();
  const error = blockingError(comments);
  const add = useAddComment(taskId);
  const [text, setText] = useState("");

  function send(e: React.FormEvent) {
    e.preventDefault();
    const body = text.trim();
    if (!body) return;
    add.mutate(body, { onSuccess: () => setText("") });
  }

  return (
    <section className="flex flex-col gap-3" aria-labelledby={`comments-${taskId}`}>
      <h3 id={`comments-${taskId}`} className="text-lg font-semibold">
        Comments
      </h3>
      {comments.isPending && <p className="text-muted-foreground">Loading…</p>}
      {error !== null && <p role="alert">{errorText(error)}</p>}
      {list?.length === 0 && (
        <p className="text-muted-foreground">No comments yet. Ask a question or leave a note.</p>
      )}
      {comments.hasNextPage && (
        <Button
          variant="outline"
          disabled={comments.isFetchingNextPage}
          onClick={() => comments.fetchNextPage()}
          className="sm:w-fit"
        >
          {comments.isFetchingNextPage ? "Loading…" : "Show earlier comments"}
        </Button>
      )}
      {list && list.length > 0 && (
        <ul className="flex flex-col gap-2">
          {list.map((c) => (
            <CommentItem
              key={c.id}
              comment={c}
              taskId={taskId}
              timeZone={timeZone}
              canEdit={canEditComment(c, userId)}
              canDelete={!isDemo && canDeleteComment(team, c, userId)}
              mine={c.author_id === userId}
            />
          ))}
        </ul>
      )}
      <form onSubmit={send} className="flex flex-col gap-2">
        <TextArea
          label="Write a comment"
          name="body"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={2}
        />
        <FormError message={add.isError ? errorText(add.error) : null} />
        <Button type="submit" disabled={add.isPending || !text.trim()} className="sm:w-fit">
          <SendIcon aria-hidden />
          {add.isPending ? "Sending…" : "Send"}
        </Button>
      </form>
    </section>
  );
}

function CommentItem({
  comment,
  taskId,
  timeZone,
  canEdit,
  canDelete,
  mine,
}: {
  comment: TaskComment;
  taskId: string;
  timeZone: string;
  canEdit: boolean;
  canDelete: boolean;
  mine: boolean;
}) {
  const edit = useEditComment(taskId);
  const remove = useDeleteComment(taskId);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(comment.body);

  function save(e: React.FormEvent) {
    e.preventDefault();
    const body = text.trim();
    if (!body) return;
    edit.mutate({ id: comment.id, body }, { onSuccess: () => setEditing(false) });
  }

  return (
    <li className="flex flex-col gap-1 rounded-xl bg-muted/60 p-3">
      <p className="text-sm text-muted-foreground">
        <span className="font-medium text-foreground">
          {mine ? "You" : (comment.author_name ?? "Someone who left")}
        </span>{" "}
        · {whenLabel(comment.created_at, timeZone)}
        {comment.edited_at && " · edited"}
      </p>
      {editing ? (
        <form onSubmit={save} className="flex flex-col gap-2">
          <TextArea
            label="Change your comment"
            name="body"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={2}
          />
          <FormError message={edit.isError ? errorText(edit.error) : null} />
          <div className="flex gap-2">
            <Button type="submit" disabled={edit.isPending || !text.trim()}>
              {edit.isPending ? "Saving…" : "Save"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditing(false)}
            >
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-base whitespace-pre-wrap">{comment.body}</p>
      )}
      {!editing && (canEdit || canDelete) && (
        <div className="flex gap-2">
          {canEdit && (
            <Button
              variant="ghost"
              onClick={() => {
                setText(comment.body); // it may have changed since, on another device
                setEditing(true);
              }}
            >
              <PencilIcon aria-hidden />
              Edit
            </Button>
          )}
          {canDelete && (
            <ConfirmButton
              variant="ghost"
              title="Delete this comment?"
              description="It will be gone for everyone. This can't be undone."
              confirmLabel="Yes, delete"
              onConfirm={() => remove.mutateAsync(comment.id)}
            >
              <Trash2Icon aria-hidden />
              Delete
            </ConfirmButton>
          )}
        </div>
      )}
    </li>
  );
}
