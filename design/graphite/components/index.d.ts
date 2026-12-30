import * as React from 'react';
type State = 'listening' | 'thinking' | 'speaking' | 'muted';
type Level = number | ((seconds: number) => number);
type Tone = 'pri' | 'warm' | 'green' | 'acc2' | 'acc' | 'red' | 'muted-c';
export interface HudProps { state?: State; level?: Level; name?: string; hint?: string; height?: number | string; onToggleMute?: () => void }
export interface SphereProps { state?: State; size?: number; level?: Level; label?: string }
export interface StatusChipProps { state?: State | string; children?: React.ReactNode }
export interface SoundBarsProps { level?: Level; state?: State; muted?: boolean }
export interface MiniOrbProps { name?: string; state?: string; muted?: boolean; onMute?: () => void; onStop?: () => void; onExpand?: () => void }
export interface IconProps { name: string; size?: number; title?: string }
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'; icon?: string; checked?: boolean }
export interface CompactButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { selected?: boolean }
export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { icon?: string; label: string; active?: boolean; tone?: 'red' | 'green'; bare?: boolean; size?: number }
export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> { label: string }
export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> { label: string; options: (string | [string, string])[] }
export interface TabsProps { items: (string | { label: string; icon?: string; title?: string })[]; value?: string; onChange?: (item: string) => void; kind?: 'pill' | 'box'; label?: string }
export interface MenuProps { label?: string; items: ('-' | { icon?: string; label: string; checked?: boolean; disabled?: boolean; onClick?: () => void })[] }
export interface ComposerProps { placeholder?: string; goal?: string; screenshot?: boolean; muted?: boolean; busy?: boolean; recording?: boolean; onSend?: (text: string) => void; onMute?: () => void; onAdd?: () => void; onRecord?: () => void; onStop?: () => void; onClearGoal?: () => void; onClearScreenshot?: () => void }
export interface ControlModeProps { mode?: 'Off' | 'Ask first' | 'On' | 'Plan only' | string; onOpen?: () => void; onStopAll?: () => void }
export interface HeaderProps { name?: string; version?: string; online?: boolean; connection?: string; caption?: string; time?: string; network?: boolean; mic?: string; controls?: boolean; onWindow?: (action: 'close' | 'minimize' | 'maximize') => void; children?: React.ReactNode }
export interface FooterProps { keys?: [string, string][]; status?: string; statusOn?: boolean; children?: React.ReactNode }
export interface PanelProps { title?: string; trailing?: React.ReactNode; tabs?: React.ReactNode | (string | { label: string; icon?: string; title?: string })[]; tabsLabel?: string; lit?: 'left' | 'right'; foot?: React.ReactNode; children?: React.ReactNode }
export interface ConnectionTagProps { online: boolean; children?: React.ReactNode }
export interface CardProps { title?: string; description?: string; children?: React.ReactNode }
export interface BadgeProps { variant?: 'info' | 'success' | 'warning' | 'danger' | 'neutral'; children: React.ReactNode }
export interface SectionHeaderProps { title: string; description?: string; trailing?: React.ReactNode }
export interface EmptyStateProps { title?: string; description?: string; mark?: string; actionText?: string; onAction?: () => void }
export interface SpinnerProps { size?: number; color?: string }
export interface ToastProps { level?: 'info' | 'success' | 'warning' | 'error'; children: React.ReactNode; onDismiss?: () => void }
export interface SettingsSectionProps { title: string; description?: string; children?: React.ReactNode }
export interface SettingRowProps { title: string; description?: string; children?: React.ReactNode }
export interface GaugeProps { label: string; value: number | null; text?: string; detail?: string; tone?: Tone | 'load'; open?: boolean }
export interface TrendChartProps { title?: string; series: { label: string; values: number[] }[]; width?: number; height?: number; from?: string; mid?: string }
export interface DetailRowsProps { title?: string; rows: [string, string, 'green'?][] }
export interface ChatTurnProps { request: string; time?: string; answer?: React.ReactNode; fact?: string; status?: 'waiting' | 'error'; onCopy?: () => void }
export interface ActivityListProps { events: { time: string; category: 'action' | 'chat' | 'system' | 'warn' | 'error'; message: string }[] }
export interface ConsoleLogProps { lines: string[] }
export interface ConfirmBannerProps { title: string; detail?: string; trust?: string; armAfter?: number; onAnswer?: (yes: boolean) => void; onAllowLonger?: () => void }
export interface CommandPaletteProps { actions: string[]; defaultQuery?: string; onRun?: (action: string) => void }
export interface FileDropProps { file?: { name: string; type: string; size: string }; onFiles?: (files: FileList) => void; onClear?: () => void }
