import { apiFetch } from "@/lib/auth"

// SA-79 — client of the interactive interview API (/interviews).

export type InterviewQuestion = {
  id: string
  position: number // 1-based
  text: string
  topic: string | null
  difficulty: "easy" | "medium" | "hard"
}

export type Interview = {
  id: string
  application_id: string
  status: "in_progress" | "completed" | "abandoned"
  progress: { answered: number; total: number }
  /** null once the interview is completed or abandoned */
  question: InterviewQuestion | null
  started_at: string
  completed_at: string | null
}

export const MAX_ANSWER_LENGTH = 4000

/** Application states from which the interview can be taken (RM-04). */
export const INTERVIEW_READY_STATES = [
  "ORIENTATION_VALIDEE",
  "ENTRETIEN_PLANIFIE",
]

export class InterviewError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(path, init)
  } catch {
    throw new InterviewError(0, "Impossible de joindre le serveur.")
  }
  if (!response.ok) {
    let message = "Une erreur est survenue."
    try {
      const body = await response.json()
      if (typeof body?.message === "string") message = body.message
    } catch {
      // keep the generic message
    }
    throw new InterviewError(response.status, message)
  }
  return response.json() as Promise<T>
}

/** Starts the interview of an application, or returns the one already open. */
export function startInterview(applicationId: string): Promise<Interview> {
  return request<Interview>("/interviews", {
    method: "POST",
    body: JSON.stringify({ application_id: applicationId }),
  })
}

/** The open interview of an application (404 when there is none). */
export function getCurrentInterview(applicationId: string): Promise<Interview> {
  return request<Interview>(
    `/interviews/current?application_id=${encodeURIComponent(applicationId)}`
  )
}

export function getInterview(interviewId: string): Promise<Interview> {
  return request<Interview>(`/interviews/${interviewId}`)
}

/** Answers the question shown; returns the next question or the completed interview. */
export function sendAnswer(
  interviewId: string,
  questionId: string,
  answer: string
): Promise<Interview> {
  return request<Interview>(`/interviews/${interviewId}/answers`, {
    method: "POST",
    body: JSON.stringify({ question_id: questionId, answer }),
  })
}

export function abandonInterview(interviewId: string): Promise<Interview> {
  return request<Interview>(`/interviews/${interviewId}/abandon`, {
    method: "POST",
  })
}
