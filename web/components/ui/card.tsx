import * as React from "react"
import { cn } from "cn"

// Só as partes em uso, com o desenho de uma pasta de processo: a aba (cabeçalho) e o corpo.
function Card({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card"
      className={cn("flex flex-col text-card-foreground", className)}
      {...props}
    />
  )
}

function CardHeader({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-header"
      className={cn(
        "w-fit max-w-full rounded-t-[0.5rem] bg-secondary pt-2 pr-5 pb-1.5 pl-4 text-secondary-foreground",
        className
      )}
      {...props}
    />
  )
}

function CardTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-title"
      className={cn("font-heading text-lg leading-tight font-semibold", className)}
      {...props}
    />
  )
}

function CardContent({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-content"
      className={cn(
        "rounded-[0.5rem] rounded-tl-none border-t-6 border-secondary bg-card p-4 md:px-6 md:py-5",
        className
      )}
      {...props}
    />
  )
}

export { Card, CardHeader, CardTitle, CardContent }
