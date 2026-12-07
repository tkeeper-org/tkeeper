import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpsConfigurator;
import com.sun.net.httpserver.HttpsServer;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.KeyManagerFactory;
import javax.net.ssl.SSLContext;
import java.io.FileInputStream;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.SecureRandom;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;
import java.util.Arrays;
import java.util.Base64;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.CRC32C;

public final class GoogleKmsFake {
    private static final Pattern PATH = Pattern.compile(
            "/v1/(projects/[^/]+/locations/[^/]+/keyRings/[^/]+/cryptoKeys/[^/:]+):(encrypt|decrypt)");
    private static final String KEY_NAME = System.getenv("GCP_KMS_KEY_NAME");
    private static final String CLIENT_EMAIL = System.getenv("GCP_KMS_CLIENT_EMAIL");
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    private final SecretKeySpec key;
    private final PublicKey serviceAccount;
    private final SecureRandom random = new SecureRandom();

    private GoogleKmsFake(SecretKeySpec key, PublicKey serviceAccount) {
        this.key = key;
        this.serviceAccount = serviceAccount;
    }

    public static void main(String[] args) throws Exception {
        var keyBytes = MessageDigest.getInstance("SHA-256").digest(KEY_NAME.getBytes(StandardCharsets.UTF_8));
        var fake = new GoogleKmsFake(new SecretKeySpec(keyBytes, "AES"), publicKey(Path.of(System.getenv("GCP_KMS_SA_PUBLIC_KEY"))));

        var server = HttpsServer.create(new InetSocketAddress(443), 0);
        server.setHttpsConfigurator(new HttpsConfigurator(tls(System.getenv("GCP_KMS_KEYSTORE"), System.getenv("GCP_KMS_KEYSTORE_PASSWORD"))));
        server.createContext("/", fake::handle);
        server.start();
        System.out.println("Google KMS fake listening for " + KEY_NAME);
    }

    private void handle(HttpExchange exchange) throws IOException {
        try (exchange) {
            var path = PATH.matcher(exchange.getRequestURI().getPath());
            if (!"POST".equals(exchange.getRequestMethod()) || !path.matches() || !KEY_NAME.equals(path.group(1))) {
                error(exchange, 404, "NOT_FOUND");
                return;
            }
            if (!authorized(exchange.getRequestHeaders().getFirst("Authorization"))) {
                error(exchange, 401, "UNAUTHENTICATED");
                return;
            }

            var body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            var operation = path.group(2);
            var response = "encrypt".equals(operation) ? encrypt(body) : decrypt(body);
            if (response == null) {
                error(exchange, 400, "INVALID_ARGUMENT");
                return;
            }

            System.out.println("Google KMS fake " + operation);
            write(exchange, 200, response);
        } catch (Exception e) {
            System.out.println("Google KMS fake failure: " + e);
        }
    }

    private String encrypt(String body) throws Exception {
        var plaintext = verified(body, "plaintext");
        if (plaintext == null) return null;

        var iv = new byte[IV_BYTES];
        random.nextBytes(iv);
        var cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, iv));
        var sealed = cipher.doFinal(plaintext);
        var ciphertext = new byte[IV_BYTES + sealed.length];
        System.arraycopy(iv, 0, ciphertext, 0, IV_BYTES);
        System.arraycopy(sealed, 0, ciphertext, IV_BYTES, sealed.length);

        return "{\"name\":\"" + KEY_NAME + "/cryptoKeyVersions/1\",\"ciphertext\":\"" + base64(ciphertext)
                + "\",\"ciphertextCrc32c\":\"" + crc32c(ciphertext) + "\",\"verifiedPlaintextCrc32c\":true"
                + ",\"protectionLevel\":\"SOFTWARE\"}";
    }

    private String decrypt(String body) throws Exception {
        var ciphertext = verified(body, "ciphertext");
        if (ciphertext == null || ciphertext.length <= IV_BYTES) return null;

        var cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, Arrays.copyOf(ciphertext, IV_BYTES)));
        byte[] plaintext;
        try {
            plaintext = cipher.doFinal(ciphertext, IV_BYTES, ciphertext.length - IV_BYTES);
        } catch (Exception e) {
            return null;
        }

        return "{\"plaintext\":\"" + base64(plaintext) + "\",\"plaintextCrc32c\":\"" + crc32c(plaintext)
                + "\",\"usedPrimary\":true,\"protectionLevel\":\"SOFTWARE\"}";
    }

    private static byte[] verified(String body, String field) {
        var value = field(body, field);
        var checksum = field(body, field + "Crc32c");
        if (value == null || checksum == null) return null;

        var data = Base64.getDecoder().decode(value);
        return Long.toString(crc32c(data)).equals(checksum) ? data : null;
    }

    private boolean authorized(String header) {
        if (header == null || !header.startsWith("Bearer ")) return false;

        var parts = header.substring("Bearer ".length()).split("\\.");
        if (parts.length != 3) return false;

        try {
            var verifier = Signature.getInstance("SHA256withRSA");
            verifier.initVerify(serviceAccount);
            verifier.update((parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII));
            var payload = new String(Base64.getUrlDecoder().decode(parts[1]), StandardCharsets.UTF_8);
            return verifier.verify(Base64.getUrlDecoder().decode(parts[2]))
                    && CLIENT_EMAIL.equals(field(payload, "iss"));
        } catch (Exception e) {
            return false;
        }
    }

    private static String field(String json, String name) {
        Matcher matcher = Pattern.compile("\"" + Pattern.quote(name) + "\"\\s*:\\s*\"([^\"]*)\"").matcher(json);
        return matcher.find() ? matcher.group(1) : null;
    }

    private static long crc32c(byte[] data) {
        var crc = new CRC32C();
        crc.update(data);
        return crc.getValue();
    }

    private static String base64(byte[] data) {
        return Base64.getEncoder().encodeToString(data);
    }

    private static void error(HttpExchange exchange, int status, String reason) throws IOException {
        write(exchange, status, "{\"error\":{\"code\":" + status + ",\"status\":\"" + reason + "\"}}");
    }

    private static void write(HttpExchange exchange, int status, String json) throws IOException {
        var bytes = json.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=UTF-8");
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
    }

    private static PublicKey publicKey(Path pem) throws Exception {
        var encoded = Files.readString(pem)
                .replace("-----BEGIN PUBLIC KEY-----", "")
                .replace("-----END PUBLIC KEY-----", "")
                .replaceAll("\\s", "");
        return KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(Base64.getDecoder().decode(encoded)));
    }

    private static SSLContext tls(String keystore, String password) throws Exception {
        var store = KeyStore.getInstance("PKCS12");
        try (var input = new FileInputStream(keystore)) {
            store.load(input, password.toCharArray());
        }
        var keys = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        keys.init(store, password.toCharArray());
        var context = SSLContext.getInstance("TLS");
        context.init(keys.getKeyManagers(), null, null);
        return context;
    }
}
