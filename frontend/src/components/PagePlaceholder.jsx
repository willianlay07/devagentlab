import { Link } from 'react-router'
import { FolderOpen, ArrowRight } from 'lucide-react'


export default function PagePlaceholder({
  title,
  description,
  linkTo = '/dashboard',
  linkLabel = 'Back to Dashboard',
}) {

  return (
    <section className="mx-auto max-w-3xl
                        rounded-2xl border
                        border-app-border
                        bg-app-surface p-8
                        text-center sm:p-12">

      <div className="mx-auto mb-5 flex h-16
                      w-16 items-center
                      justify-center rounded-2xl
                      bg-app-primary/15
                      text-indigo-300">

        <FolderOpen size={30} />

      </div>

      <h2 className="text-xl font-semibold
                     sm:text-2xl">

        {title}

      </h2>

      <p className="mx-auto mt-3 max-w-md
                    text-sm leading-relaxed
                    text-app-muted">

        {description}

      </p>

      <Link
        to={linkTo}
        className="mt-6 inline-flex
                   items-center gap-2 rounded-lg
                   bg-app-primary px-4 py-2.5
                   text-sm font-medium text-white
                   hover:bg-app-primary-hover"
      >

        {linkLabel}

        <ArrowRight size={16} />

      </Link>

    </section>
  )
}