import { zodResolver } from "@hookform/resolvers/zod"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  fieldClass,
  footerLinkClass,
  GameAuthLayout,
  labelClass,
  messageClass,
  submitClass,
} from "@/components/Common/GameAuthLayout"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"

// Granice daty urodzenia, takie same jak w backendzie (app/models.py).
const MIN_BIRTH_DATE = "1900-01-01"
// dzisiejsza data w strefie gracza, w formacie RRRR-MM-DD (jak w <input type="date">)
const today = () => new Date().toLocaleDateString("sv-SE")

const formSchema = z
  .object({
    full_name: z.string().min(1, { message: "Podaj imię" }),
    email: z.email({ message: "Podaj poprawny adres e-mail" }),
    birth_date: z
      .string()
      .min(1, { message: "Podaj datę urodzenia" })
      .refine((value) => value <= today(), {
        message: "Data urodzenia nie może być z przyszłości",
      })
      .refine((value) => value >= MIN_BIRTH_DATE, {
        message: "Data urodzenia nie może być wcześniejsza niż 1900 rok",
      }),
    password: z
      .string()
      .min(1, { message: "Podaj hasło" })
      .min(8, { message: "Hasło musi mieć co najmniej 8 znaków" }),
    confirm_password: z.string().min(1, { message: "Powtórz hasło" }),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Hasła nie są takie same",
    path: ["confirm_password"],
  })

type FormData = z.infer<typeof formSchema>

export const Route = createFileRoute("/signup")({
  component: SignUp,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Rejestracja",
      },
    ],
  }),
})

function SignUp() {
  const { signUpMutation } = useAuth()
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      full_name: "",
      email: "",
      birth_date: "",
      password: "",
      confirm_password: "",
    },
  })

  const onSubmit = (data: FormData) => {
    if (signUpMutation.isPending) return
    // powtórzone hasło sprawdza tylko formularz, serwer go nie dostaje
    const { confirm_password: _confirm_password, ...submitData } = data
    signUpMutation.mutate(submitData)
  }

  return (
    <GameAuthLayout
      title="Rejestracja"
      footer={
        <>
          Masz już konto?{" "}
          <RouterLink to="/login" className={footerLinkClass}>
            Zaloguj się
          </RouterLink>
        </>
      }
    >
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit)}
          // walidację robi zod (polskie komunikaty), nie dymki przeglądarki
          noValidate
          // odstęp między polami: 0.9rem = gap-4 (1rem) pomniejszony o 10%
          className="flex flex-1 flex-col justify-center gap-[0.9rem] py-6"
        >
          <FormField
            control={form.control}
            name="full_name"
            render={({ field }) => (
              <FormItem>
                <FormLabel className={labelClass}>Imię</FormLabel>
                <FormControl>
                  <Input
                    data-testid="full-name-input"
                    placeholder="Jak cię zwać?"
                    type="text"
                    autoComplete="name"
                    className={fieldClass}
                    {...field}
                  />
                </FormControl>
                <FormMessage className={messageClass} />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="email"
            render={({ field }) => (
              <FormItem>
                <FormLabel className={labelClass}>E-mail</FormLabel>
                <FormControl>
                  <Input
                    data-testid="email-input"
                    placeholder="twoj@adres.pl"
                    type="email"
                    autoComplete="email"
                    className={fieldClass}
                    {...field}
                  />
                </FormControl>
                <FormMessage className={messageClass} />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="birth_date"
            render={({ field }) => (
              <FormItem>
                <FormLabel className={labelClass}>Data urodzenia</FormLabel>
                <FormControl>
                  <Input
                    data-testid="birth-date-input"
                    type="date"
                    min={MIN_BIRTH_DATE}
                    max={today()}
                    autoComplete="bday"
                    // ciemny kalendarz i ikonka pasujące do panelu
                    className={`${fieldClass} [color-scheme:dark]`}
                    {...field}
                  />
                </FormControl>
                <FormMessage className={messageClass} />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="password"
            render={({ field }) => (
              <FormItem>
                <FormLabel className={labelClass}>Hasło</FormLabel>
                <FormControl>
                  <PasswordInput
                    data-testid="password-input"
                    placeholder="Co najmniej 8 znaków"
                    autoComplete="new-password"
                    className={fieldClass}
                    {...field}
                  />
                </FormControl>
                <FormMessage className={messageClass} />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="confirm_password"
            render={({ field }) => (
              <FormItem>
                <FormLabel className={labelClass}>Powtórz hasło</FormLabel>
                <FormControl>
                  <PasswordInput
                    data-testid="confirm-password-input"
                    placeholder="Powtórz hasło"
                    autoComplete="new-password"
                    className={fieldClass}
                    {...field}
                  />
                </FormControl>
                <FormMessage className={messageClass} />
              </FormItem>
            )}
          />

          <LoadingButton
            type="submit"
            loading={signUpMutation.isPending}
            className={submitClass}
          >
            Zarejestruj
          </LoadingButton>
        </form>
      </Form>
    </GameAuthLayout>
  )
}
