import type { ActionFeedback } from "../types"

export function buildTaskRunFeedback(newCount: number): ActionFeedback {
  return {
    tone: "success",
    title: `任务运行完成，新增 ${newCount} 篇文章。`,
    description: "任务状态和最近运行记录已从后端刷新。",
  }
}

export function buildTaskPauseFeedback(): ActionFeedback {
  return {
    tone: "success",
    title: "任务已暂停，恢复前不会自动执行。",
    description: "你仍然可以在任务操作中手动运行。",
  }
}

export function buildTaskResumeFeedback(): ActionFeedback {
  return {
    tone: "success",
    title: "任务已恢复，定时执行重新生效。",
    description: "任务会继续按照配置的 Cron 周期运行。",
  }
}

export function buildTaskArchiveFeedback(): ActionFeedback {
  return {
    tone: "success",
    title: "任务已从当前工作区删除。",
    description: "该任务已停止调度，历史运行记录和文章仍保留在后端。",
  }
}

export function buildTaskActionErrorFeedback(error: unknown): ActionFeedback {
  return {
    tone: "error",
    title: "任务操作失败。",
    description: error instanceof Error ? error.message : "未知错误",
  }
}
