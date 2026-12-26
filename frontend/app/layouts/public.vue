<!--
  Patient-facing layout — no app sidebar, no sticky chrome, and no product
  header or footer: the page shows the clinic's own content only. Used by
  /p/budget/<token> (ADR 0006), check-in, consent and push pages. Mobile-first.
-->
<template>
  <div class="min-h-screen bg-[var(--ui-bg)] flex flex-col">
    <main class="flex-1">
      <slot />
    </main>
  </div>
</template>
