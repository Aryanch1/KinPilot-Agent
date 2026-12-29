export interface KinApproval {
  id: number; action: string; label: string; risk: string;
  consequence: string; status: string; note: string | null;
  createdAt: string; expiresAt: string;
}
export interface KinMember {
  id: number; name: string; relation: string | null;
  birthMonth: number | null; birthDay: number | null;
  birthYear: number | null; addedOn: string;
}
export interface KinEvent { id: number; title: string; date: string }
export interface KinGift {
  id: number; memberId: number; idea: string;
  budget: number | null; bought: boolean;
}
export interface KinTask {
  id: number; title: string; memberId: number; done: boolean;
}
export interface KinContact {
  id: number; memberId: number; kind: string; date: string;
}
export interface KinNote { id: number; memberId: number; text: string }
export interface KinImportantDate { id: number; title: string; date: string }
export interface KinReminder {
  id: number; title: string; due: string; done: boolean;
}
export interface KinFollowUp {
  id: number; title: string; done: boolean; createdAt: string;
}
export interface KinState {
  preferences: Record<string, string>;
  members: KinMember[];
  events: KinEvent[];
  gifts: KinGift[];
  tasks: KinTask[];
  contacts: KinContact[];
  notes: KinNote[];
  importantDates: KinImportantDate[];
  approvals: KinApproval[];
  reminders: KinReminder[];
  followUps: KinFollowUp[];
  counters: {
    member: number; event: number; gift: number; task: number;
    contact: number; note: number; importantDate: number;
    approval: number; reminder: number; followUp: number;
  };
}
export interface KinResult {
  state: KinState; tool: string; plan: string; reply: string;
}
export function blankState(): KinState;
export function handle(
  state: KinState,
  command: string,
  options?: { now?: Date | string; geminiAnswer?: string; mode?: string }
): KinResult;
export function briefing(state: KinState, now: Date): string;
