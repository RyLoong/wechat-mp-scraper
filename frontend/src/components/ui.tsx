import { Children, cloneElement, isValidElement, useId } from "react"
import type { ReactElement, ReactNode } from "react"
import {
  Alert,
  Badge as AntBadge,
  Button as AntButton,
  Card as AntCard,
  Col,
  Input as AntInput,
  Modal as AntModal,
  Row,
  Select as AntSelect,
  Checkbox as AntCheckbox,
  Segmented as AntSegmented,
  Tag,
} from "antd"
import type { InputProps } from "antd"

type Tone = "default" | "secondary" | "outline" | "danger" | "success"

export function Badge({ children, tone = "secondary" }: { children: ReactNode; tone?: Tone }) {
  const color = {
    default: "blue",
    secondary: "geekblue",
    outline: "default",
    danger: "red",
    success: "green",
  }[tone]

  return <Tag color={color} className="m-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold">{children}</Tag>
}

export function Button({
  children,
  variant = "primary",
  className = "",
  iconOnly = false,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  children: ReactNode
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger"
  iconOnly?: boolean
}) {
  const { onClick, disabled, id, title: buttonTitle, name, style, "aria-label": ariaLabel } = props
  const danger = variant === "danger"
  const antType = variant === "primary" || danger ? "primary" : variant === "ghost" ? "text" : "default"

  return (
    <AntButton
      className={[
        "inline-flex items-center justify-center font-semibold",
        iconOnly ? "ant-btn-icon-only" : "",
        className,
      ].join(" ")}
      danger={danger}
      disabled={disabled}
      htmlType="button"
      id={id}
      name={name}
      onClick={onClick as React.MouseEventHandler<HTMLElement> | undefined}
      shape="round"
      style={style}
      title={buttonTitle}
      type={antType}
      aria-label={ariaLabel}
    >
      {children}
    </AntButton>
  )
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <AntCard className={`rounded-2xl border border-gray-100 shadow-sm hover:shadow-md transition-shadow ${className}`} styles={{ body: { padding: 0 } }}>{children}</AntCard>
}

export function CardHeader({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`space-y-1.5 p-5 pb-3 ${className}`}>{children}</div>
}

export function CardTitle({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <h2 className={`text-base font-semibold tracking-tight text-gray-950 ${className}`}>{children}</h2>
}

export function CardDescription({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <p className={`text-[13px] font-medium leading-relaxed text-gray-400 ${className}`}>{children}</p>
}

export function CardContent({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`p-5 pt-0 ${className}`}>{children}</div>
}

export function Modal({
  title,
  description,
  open,
  onClose,
  children,
  footer,
}: {
  title: string
  description?: string
  open: boolean
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
}) {
  if (!open) return null

  return (
    <AntModal
      centered
      footer={footer ? <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">{footer}</div> : null}
      onCancel={onClose}
      open={open}
      title={
        <div>
          <div className="text-lg font-bold text-gray-950">{title}</div>
          {description ? <div className="mt-1 text-xs font-medium leading-5 text-gray-400">{description}</div> : null}
        </div>
      }
      width={720}
    >
      <div className="max-h-[70vh] overflow-y-auto py-2">{children}</div>
    </AntModal>
  )
}

export function Field({
  label,
  children,
  className = "",
}: {
  label: string
  children: ReactNode
  className?: string
}) {
  const id = useId()
  const control = isValidElement<{ id?: string }>(children)
    ? cloneElement(children, { id })
    : children
  return (
    <div className={`space-y-1.5 text-xs font-bold text-gray-600 ${className}`}>
      <label htmlFor={id}>{label}</label>
      <div>{control}</div>
    </div>
  )
}

export function Input(props: InputProps) {
  const { onChange, value, placeholder, type, disabled, id, name, autoComplete, prefix } = props
  return (
    <AntInput
      autoComplete={autoComplete}
      className="w-full font-medium"
      disabled={disabled}
      id={id}
      name={name}
      onChange={onChange}
      placeholder={placeholder}
      prefix={prefix}
      size="middle"
      type={type}
      value={value as string | number | undefined}
    />
  )
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  const { children, onChange, value, disabled, id, name } = props
  const options = Children.toArray(children)
    .map((child) => {
        if (!isValidElement<React.OptionHTMLAttributes<HTMLOptionElement>>(child)) return null
        const option = child as ReactElement<React.OptionHTMLAttributes<HTMLOptionElement>>
        return { label: option.props.children, value: String(option.props.value) }
      })
    .filter((item): item is { label: ReactNode; value: string } => item !== null)

  const commitChange = (next: string) => {
    onChange?.({ target: { value: next } } as React.ChangeEvent<HTMLSelectElement>)
  }

  return (
    <div className="relative">
      <AntSelect
        aria-hidden="true"
        className="w-full text-xs font-medium"
        disabled={disabled}
        onChange={commitChange}
        onSelect={commitChange}
        options={options}
        size="middle"
        value={value === undefined ? undefined : String(value)}
      />
      <select
        aria-label={props["aria-label"]}
        className="pointer-events-none absolute inset-0 h-full w-full opacity-0"
        disabled={disabled}
        id={id}
        name={name}
        onChange={onChange}
        tabIndex={-1}
        value={value === undefined ? undefined : String(value)}
      >
        {children}
      </select>
    </div>
  )
}

export function PageHeader({
  badge,
  title,
  description,
  actions,
}: {
  badge: string
  title: string
  description?: string
  actions?: ReactNode
}) {
  return (
    <div className="mb-5 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
      <div className="min-w-0 max-w-3xl space-y-2">
        <Badge>{badge}</Badge>
        <h1 className="break-words text-2xl font-bold leading-tight tracking-normal text-gray-950 lg:text-[30px]">{title}</h1>
        {description ? <p className="text-[13px] font-medium leading-6 text-gray-400">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2 lg:shrink-0 lg:justify-end">{actions}</div> : null}
    </div>
  )
}

export function FeedbackCard({
  tone,
  title,
  description,
}: {
  tone: "success" | "error"
  title: string
  description: string
}) {
  const classes =
    tone === "error"
      ? "error"
      : "success"

  return (
    <Alert className="rounded-2xl" description={description} title={title} showIcon type={classes} />
  )
}

export function Checkbox({
  checked,
  children,
  onChange,
}: {
  checked: boolean
  children: ReactNode
  onChange: (checked: boolean) => void
}) {
  return (
    <AntCheckbox
      checked={checked}
      className="text-xs font-bold text-gray-600"
      onChange={(event) => onChange(event.target.checked)}
    >
      {children}
    </AntCheckbox>
  )
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T
  options: Array<{ label: ReactNode; value: T }>
  onChange: (value: T) => void
}) {
  return (
    <AntSegmented
      block
      className="w-full"
      options={options}
      shape="round"
      value={value}
      onChange={(next) => onChange(String(next) as T)}
    />
  )
}

export function SimpleTable({
  columns,
  rows,
  template,
  minWidth = "720px",
}: {
  columns: string[]
  rows: ReactNode
  template?: string
  minWidth?: string
}) {
  const gridTemplateColumns = template ?? `repeat(${columns.length}, minmax(0, 1fr))`

  return (
    <div className="overflow-x-auto rounded-xl border border-gray-100 bg-white">
      <div style={{ minWidth }}>
        <div className="grid items-center bg-gray-50/80 px-5 py-3.5 text-[11px] font-bold uppercase tracking-wider text-gray-500" style={{ gridTemplateColumns }}>
          {columns.map((column, index) => (
            <span key={column} className={index === columns.length - 1 ? "text-right block w-full" : "block min-w-0"}>{column}</span>
          ))}
        </div>
        <div className="divide-y divide-gray-100/80">{rows}</div>
      </div>
    </div>
  )
}

export function ResponsiveGrid({
  children,
  minColWidth = 260,
  gutter = [16, 16],
}: {
  children: ReactNode
  minColWidth?: number
  gutter?: [number, number]
}) {
  return (
    <Row gutter={gutter}>
      {Array.isArray(children) ? children.map((child, index) => (
        <Col key={index} xs={24} md={12} xl={Math.max(6, Math.floor(24 / Math.max(1, Math.floor(1200 / minColWidth))))}>
          {child}
        </Col>
      )) : (
        <Col xs={24}>{children}</Col>
      )}
    </Row>
  )
}
