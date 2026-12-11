# Acoutiks Mobile

## Gerar APK automaticamente

O repositório contém um workflow do GitHub Actions que compila um APK quando um arquivo ZIP é adicionado ou atualizado.

1. Abra o repositório e escolha **Add file → Upload files**.
2. Envie **um ZIP por vez** contendo o projeto Android/Gradle completo. Pode colocar o ZIP na raiz ou em uma pasta.
3. Confirme o commit na branch `main`.
4. Abra a aba **Actions** e entre na execução **Build APK from uploaded ZIP**.
5. Quando terminar com sucesso, baixe o artefato **Acoutiks-Mobile-APK** na seção **Artifacts** da execução.

O APK ficará disponível no artefato por 30 dias.

### Estrutura esperada dentro do ZIP

O arquivo precisa conter o projeto Android completo, incluindo:

- `gradlew`
- `gradle/wrapper/gradle-wrapper.jar`
- `gradle/wrapper/gradle-wrapper.properties`
- `settings.gradle` ou `settings.gradle.kts`
- os arquivos Gradle do módulo Android (por exemplo, `app/build.gradle` ou `app/build.gradle.kts`)

O workflow procura o projeto mesmo quando ele está dentro de uma pasta no ZIP.

### Observações

- Envie apenas um ZIP por commit/push.
- O workflow gera uma **build debug** (`assembleDebug`), adequada para teste e instalação manual. Uma versão de publicação exige configuração de assinatura release.
- Pelo navegador/celular, o limite de envio de um arquivo ao repositório é 25 MiB. Pelo Git, o limite de um arquivo comum é 100 MiB; arquivos maiores exigem Git LFS. O workflow está configurado para baixar arquivos Git LFS.
- O repositório ainda precisa receber o primeiro ZIP válido para que possamos testar uma compilação real.
