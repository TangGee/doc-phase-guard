# Hook Behavior

Doc Phase Guard is a Stop hook. It runs when the agent is about to end a turn.

The hook reads the recent transcript tail and checks whether the latest assistant answer includes one of these markers:

```text
文档审计：已更新 - <更新内容>
文档审计：无需更新 - <原因>
```

If the marker is missing after task activity, the hook blocks the Stop event and injects a continuation prompt. The main agent then decides whether documentation should be changed.

The hook also blocks when the transcript or final answer indicates unfinished actionable work, unless the answer describes a real blocker such as missing user input, permissions, or external state.

The hook fails open for non-Stop events and caps repeated documentation-audit blocks to reduce loop risk.
