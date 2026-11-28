package br.com.escalaprofissional.offline;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.view.Menu;
import android.view.MenuItem;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.JavascriptInterface;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Button;
import android.widget.Toast;
import android.content.SharedPreferences;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.graphics.Color;
import android.view.Gravity;
import android.view.Window;
import android.view.View;
import android.view.WindowInsets;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.SocketTimeoutException;

public class MainActivity extends Activity {
    private WebView web;
    private SharedPreferences prefs;
    private ConnectivityManager connectivity;
    private ConnectivityManager.NetworkCallback wifiCallback;
    private Network wifiNetwork;
    private boolean firstLoad = true;
    private static final String KEY_URL = "server_url";
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("escala_config", MODE_PRIVATE);
        connectivity = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
        LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
        TextView bar = new TextView(this); bar.setText("ESCALA BASSEHUMMER  •  SERVIDOR LOCAL");
        bar.setTextColor(Color.WHITE); bar.setTextSize(12); bar.setSingleLine(true);
        bar.setBackgroundColor(Color.rgb(20,39,68)); bar.setPadding(10,6,10,6); bar.setGravity(Gravity.CENTER);
        root.addView(bar);
        LinearLayout actions = new LinearLayout(this); actions.setOrientation(LinearLayout.HORIZONTAL);
        Button connect = new Button(this); connect.setText("Localizar PC");
        connect.setOnClickListener(v -> discoverServer(true));
        Button manual = new Button(this); manual.setText("Configurar IP");
        manual.setOnClickListener(v -> configureServer());
        Button refresh = new Button(this); refresh.setText("Atualizar");
        refresh.setOnClickListener(v -> { if (web.getUrl() == null) discoverServer(true); else { web.reload(); } });
        actions.addView(connect, new LinearLayout.LayoutParams(0, -2, 1));
        actions.addView(manual, new LinearLayout.LayoutParams(0, -2, 1));
        actions.addView(refresh, new LinearLayout.LayoutParams(0, -2, 1));
        root.addView(actions);
        web = new WebView(this); web.getSettings().setJavaScriptEnabled(true); web.getSettings().setDomStorageEnabled(true); web.getSettings().setAllowFileAccess(true); web.getSettings().setCacheMode(android.webkit.WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedError(WebView view, android.webkit.WebResourceRequest request, android.webkit.WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request.isForMainFrame()) Toast.makeText(MainActivity.this, "Não foi possível acessar o PC. Confira o Wi-Fi e o servidor.", Toast.LENGTH_LONG).show();
            }
        });
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new NativeBridge(), "NativeBridge");
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        setContentView(root);
        // Android 15 (target SDK 35) pode desenhar a janela atrás das barras do sistema.
        // Aplica os insets reais ao contêiner nativo para manter cabeçalho e rodapé visíveis.
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        root.requestApplyInsets();
        // Interface embarcada no APK: abre mesmo sem rede e usa o cache local.
        web.loadUrl("file:///android_asset/index.html");
        connectOnlyThroughWifi();
    }

    // Mantém todo o processo (inclusive WebView) vinculado exclusivamente ao Wi-Fi.
    // Os dados móveis podem permanecer ligados, mas não são usados pelo aplicativo.
    private void connectOnlyThroughWifi() {
        NetworkRequest request = new NetworkRequest.Builder()
                // Não exigir nem remover NET_CAPABILITY_INTERNET: o Wi-Fi pode
                // ter internet ou ser apenas uma rede local, e ambos devem funcionar.
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .build();
        wifiCallback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) {
                wifiNetwork = network;
                connectivity.bindProcessToNetwork(network);
                runOnUiThread(() -> {
                    if (firstLoad) {
                        firstLoad = false;
                        discoverServer(false);
                    }
                });
            }
            @Override public void onLost(Network network) {
                if (wifiNetwork != null && wifiNetwork.equals(network)) {
                    wifiNetwork = null;
                    // Não desvincula o processo: evita fallback para os dados móveis.
                    runOnUiThread(() -> Toast.makeText(MainActivity.this,
                            "Wi-Fi desconectado. O aplicativo não utilizará os dados móveis.", Toast.LENGTH_LONG).show());
                }
            }
        };
        try {
            connectivity.requestNetwork(request, wifiCallback);
        } catch (Exception e) {
            Toast.makeText(this, "Não foi possível aguardar uma rede Wi-Fi. Ative o Wi-Fi e tente novamente.", Toast.LENGTH_LONG).show();
        }
    }

    private void discoverServer(boolean showFeedback) {
        if (wifiNetwork == null) {
            Toast.makeText(this, "Ative o Wi-Fi para localizar o computador. O app não utilizará dados móveis.", Toast.LENGTH_LONG).show();
            return;
        }
        if (showFeedback) Toast.makeText(this, "Procurando o computador na rede Wi-Fi...", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            String foundUrl = null;
            try (DatagramSocket socket = new DatagramSocket(null)) {
                socket.setReuseAddress(true);
                socket.bind(new InetSocketAddress(0));
                socket.setBroadcast(true);
                socket.setSoTimeout(2500);
                wifiNetwork.bindSocket(socket);
                byte[] request = "ESCALA_BASSEHUMMER_DISCOVER".getBytes(java.nio.charset.StandardCharsets.UTF_8);
                DatagramPacket packet = new DatagramPacket(request, request.length,
                        InetAddress.getByName("255.255.255.255"), 8766);
                socket.send(packet);
                byte[] buffer = new byte[256];
                DatagramPacket response = new DatagramPacket(buffer, buffer.length);
                socket.receive(response);
                String answer = new String(response.getData(), response.getOffset(), response.getLength(), java.nio.charset.StandardCharsets.UTF_8).trim();
                if (answer.startsWith("ESCALA_BASSEHUMMER_SERVER:")) {
                    String port = answer.substring(answer.lastIndexOf(':') + 1);
                    foundUrl = "http://" + response.getAddress().getHostAddress() + ":" + port + "/";
                }
            } catch (SocketTimeoutException timeout) {
                // Sem resposta: usa o endereço salvo ou oferece configuração manual.
            } catch (Exception ignored) { }
            final String result = foundUrl;
            runOnUiThread(() -> {
                if (result != null) {
                    prefs.edit().putString(KEY_URL, result).apply();
                    web.loadUrl("file:///android_asset/index.html");
                    if (showFeedback) Toast.makeText(this, "Computador localizado: " + result, Toast.LENGTH_LONG).show();
                } else {
                    String saved = prefs.getString(KEY_URL, "");
                    if (!saved.isEmpty()) {
                        web.loadUrl("file:///android_asset/index.html");
                        if (showFeedback) Toast.makeText(this, "Não localizei automaticamente. Tentando o endereço salvo.", Toast.LENGTH_LONG).show();
                    } else {
                        Toast.makeText(this, "Não encontrei o servidor. Confira se o BAT está aberto e tente Configurar IP.", Toast.LENGTH_LONG).show();
                        configureServer();
                    }
                }
            });
        }).start();
    }

    private void configureServer() {
        EditText input = new EditText(this); input.setSingleLine(true); input.setHint("http://192.168.0.100:8765");
        input.setText(prefs.getString(KEY_URL,"")); input.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        new AlertDialog.Builder(this).setTitle("Endereço do computador").setMessage("Digite o endereço do servidor na rede Wi-Fi. Exemplo: http://192.168.0.100:8765").setView(input)
            .setPositiveButton("Conectar",(d,w)->{
                String url = normalizeServerUrl(input.getText().toString());
                if (url == null) {
                    Toast.makeText(this, "Endereço inválido. Informe o IP do PC, por exemplo 192.168.0.100:8765.", Toast.LENGTH_LONG).show();
                    configureServer();
                    return;
                }
                prefs.edit().putString(KEY_URL,url).apply();
                web.loadUrl("file:///android_asset/index.html");
            })
            .setNegativeButton("Cancelar",(d,w)->{if(web.getUrl()==null) finish();}).setCancelable(false).show();
    }

    private String normalizeServerUrl(String value) {
        if (value == null) return null;
        String raw = value.trim();
        if (raw.isEmpty()) return null;
        if (!raw.startsWith("http://") && !raw.startsWith("https://")) raw = "http://" + raw;
        try {
            URI parsed = new URI(raw);
            String scheme = parsed.getScheme();
            String host = parsed.getHost();
            if (host == null || !("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))) return null;
            int port = parsed.getPort() == -1 ? 8765 : parsed.getPort();
            if (port < 1 || port > 65535) return null;
            // O painel do servidor fica na raiz; remove barras e caminhos acidentais.
            return new URI(scheme.toLowerCase(), null, host, port, "/", null, null).toString();
        } catch (URISyntaxException ex) {
            return null;
        }
    }
    @Override public boolean onCreateOptionsMenu(Menu menu){menu.add("Localizar computador na rede").setOnMenuItemClickListener(item->{discoverServer(true);return true;});menu.add("Configurar servidor").setOnMenuItemClickListener(item->{configureServer();return true;});menu.add("Atualizar").setOnMenuItemClickListener(item->{web.reload();return true;});return true;}
    private class NativeBridge {
        @JavascriptInterface public String serverUrl() {
            return prefs.getString(KEY_URL, "");
        }
    }

    @Override public void onBackPressed(){if(web!=null&&web.canGoBack())web.goBack();else super.onBackPressed();}
    @Override public void onDestroy() {
        if (connectivity != null && wifiCallback != null) {
            try { connectivity.unregisterNetworkCallback(wifiCallback); } catch (Exception ignored) {}
            try { connectivity.bindProcessToNetwork(null); } catch (Exception ignored) {}
        }
        super.onDestroy();
    }
}
