export function decodeBase64url(value: string): ArrayBuffer {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/')
  return Uint8Array.from(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, '=')),
    char => char.charCodeAt(0)).buffer
}

export function encodeBase64url(value: ArrayBuffer): string {
  return btoa(Array.from(new Uint8Array(value), byte => String.fromCharCode(byte)).join(''))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

type DescriptorJSON = Omit<PublicKeyCredentialDescriptor, 'id'> & { id: string }
export type CreationOptionsJSON = Omit<PublicKeyCredentialCreationOptions, 'challenge' | 'user' | 'excludeCredentials'> & {
  challenge: string
  user: Omit<PublicKeyCredentialUserEntity, 'id'> & { id: string }
  excludeCredentials?: DescriptorJSON[]
}
export type RequestOptionsJSON = Omit<PublicKeyCredentialRequestOptions, 'challenge' | 'allowCredentials'> & {
  challenge: string
  allowCredentials?: DescriptorJSON[]
}

export function creationOptions(options: CreationOptionsJSON): PublicKeyCredentialCreationOptions {
  return {
    ...options,
    challenge: decodeBase64url(options.challenge),
    user: { ...options.user, id: decodeBase64url(options.user.id) },
    excludeCredentials: options.excludeCredentials?.map(item => ({ ...item, id: decodeBase64url(item.id) })),
  }
}

export function requestOptions(options: RequestOptionsJSON): PublicKeyCredentialRequestOptions {
  return {
    ...options,
    challenge: decodeBase64url(options.challenge),
    allowCredentials: options.allowCredentials?.map(item => ({ ...item, id: decodeBase64url(item.id) })),
  }
}

export function credentialJSON(credential: PublicKeyCredential) {
  const response = credential.response
  const clientDataJSON = encodeBase64url(response.clientDataJSON)
  const fields = 'attestationObject' in response
    ? {
        clientDataJSON,
        attestationObject: encodeBase64url((response as AuthenticatorAttestationResponse).attestationObject),
        transports: (response as AuthenticatorAttestationResponse).getTransports?.() ?? [],
      }
    : assertionJSON(response as AuthenticatorAssertionResponse)
  return {
    id: credential.id,
    rawId: encodeBase64url(credential.rawId),
    type: credential.type,
    response: fields,
    clientExtensionResults: credential.getClientExtensionResults(),
    authenticatorAttachment: credential.authenticatorAttachment,
  }
}

function assertionJSON(response: AuthenticatorAssertionResponse) {
  return {
    clientDataJSON: encodeBase64url(response.clientDataJSON),
    authenticatorData: encodeBase64url(response.authenticatorData),
    signature: encodeBase64url(response.signature),
    userHandle: response.userHandle ? encodeBase64url(response.userHandle) : null,
  }
}
