import streamlit as st
from config import LLM_API_LIST
import server.models.ollama as ollama
from server.stores.config_store import CONFIG_STORE
from server.models.llm_api import check_openai_llm
from frontend.i18n import t
from frontend.state import init_llm_sp, init_ollama_endpoint, init_api_base, init_api_model, init_api_key, create_llm_instance

st.header(t("llm.title"))
st.caption(t("llm.caption"), help=t("llm.help"))

init_llm_sp()

sp = st.session_state.llm_service_provider_selected
llm = LLM_API_LIST[sp]

init_ollama_endpoint()
init_api_base(sp)
init_api_model(sp)
init_api_key(sp)

def save_current_llm_info():
    sp = st.session_state.llm_service_provider_selected
    if sp == "Ollama":
        if st.session_state.ollama_model_selected is not None:
            CONFIG_STORE.put(key="current_llm_info", val={
            "service_provider": sp,
            "model": st.session_state.ollama_model_selected,
            })
    else:
        api_key = sp + "_api_key"
        model_key = sp + "_model_selected"
        base_key = sp + "_api_base"
        if st.session_state[model_key] is not None and st.session_state[api_key] is not None and st.session_state[base_key] is not None:
            CONFIG_STORE.put(key="current_llm_info", val={
                "service_provider": sp,
                "model": st.session_state[model_key],
                "api_base": st.session_state[base_key],
                "api_key": st.session_state[api_key],
                "api_key_valid": st.session_state[api_key + "_valid"],
            })
        else:
            st.warning(t("llm.fill_fields"))

def update_llm_service_provider():
    selected_option = st.session_state["llm_service_provider"]
    st.session_state.llm_service_provider_selected = selected_option
    CONFIG_STORE.put(key="llm_service_provider_selected", val={"llm_service_provider_selected": selected_option})
    if selected_option != "Ollama":
        init_api_base(selected_option)
        init_api_model(selected_option)
        init_api_key(selected_option)
    save_current_llm_info()

def init_llm_options():
    llm_options = list(LLM_API_LIST.keys())
    col1, _, col2 = st.columns([5, 4, 1], vertical_alignment="bottom")
    with col1:
        option = st.selectbox(
            t("llm.select_provider"),
            llm_options,
            index=llm_options.index(st.session_state.llm_service_provider_selected),
            key="llm_service_provider",
            on_change=update_llm_service_provider,
        )

    if option is not None and option != st.session_state.llm_service_provider_selected:
        CONFIG_STORE.put(key="llm_service_provider_selected", val={
            "llm_service_provider_selected": option, 
        })
    
    current_llm_info = CONFIG_STORE.get(key="current_llm_info")

    if current_llm_info is None:
        save_current_llm_info()

init_llm_options()

option = st.session_state.llm_service_provider_selected

def change_ollama_endpoint():
    st.session_state.ollama_api_url = st.session_state.ollama_endpoint
    if ollama.is_alive():
        name = option + "_api_url" # e.g. "Ollama_api_url"
        CONFIG_STORE.put(key=name, val={
            name: st.session_state.ollama_api_url, 
        })
        save_current_llm_info()
    else:
        st.warning(t("llm.ollama_not_running"))

def change_ollama_model():
    st.session_state.ollama_model_selected = st.session_state.ollama_model_name
    name = option + "_model_selected" # e.g. "Ollama_model_selected"
    CONFIG_STORE.put(key=name, val={
        name: st.session_state.ollama_model_selected,
    })
    save_current_llm_info()

def change_llm_api_base():
    name = option + "_api_base"
    cleaned_endpoint = st.session_state.llm_api_endpoint.strip().replace("`", "")
    st.session_state[name] = cleaned_endpoint
    CONFIG_STORE.put(key=name, val={
        name: cleaned_endpoint,
    })
    api_key_name = option + "_api_key"
    valid_key = api_key_name + "_valid"
    api_key_val = st.session_state.llm_api_key if "llm_api_key" in st.session_state else None
    is_valid = False
    if api_key_val is not None and api_key_val != "":
        is_valid = check_openai_llm(st.session_state.llm_api_model, cleaned_endpoint, api_key_val)
    st.session_state[valid_key] = is_valid
    CONFIG_STORE.put(key=valid_key, val={
        valid_key: is_valid,
    })
    save_current_llm_info()
    if is_valid:
        print("API key is valid")
    else:
        print("LLM API verification failed. Please verify provider settings / network access.")

def change_llm_api_key():
    name = option + "_api_key" # e.g. "OpenAI_api_key"
    st.session_state[name] = st.session_state.llm_api_key
    CONFIG_STORE.put(key=name, val={
        name: st.session_state.llm_api_key, 
    })
    is_valid = check_openai_llm(st.session_state.llm_api_model, st.session_state.llm_api_endpoint.strip().replace("`", ""), st.session_state.llm_api_key)
    st.session_state[name + "_valid"] = is_valid
    CONFIG_STORE.put(key=name + "_valid", val={ # e.g. "OpenAI_api_key_valid"
        name + "_valid": is_valid, 
    })
    save_current_llm_info()
    if is_valid:
        print("API key is valid")
    else:
        print("LLM API verification failed. Please verify provider settings / network access.")
 
def change_llm_api_model():
    name = option + "_model_selected" # e.g. "OpenAI_model_selected"
    st.session_state[name] = st.session_state.llm_api_model
    CONFIG_STORE.put(key=name, val={
        name: st.session_state.llm_api_model,
    })
    api_key_name = option + "_api_key"
    valid_key = api_key_name + "_valid"
    cleaned_endpoint = (st.session_state.llm_api_endpoint.strip().replace("`", "")
                        if "llm_api_endpoint" in st.session_state else "")
    api_key_val = st.session_state.llm_api_key if "llm_api_key" in st.session_state else None
    is_valid = False
    if api_key_val is not None and api_key_val != "" and cleaned_endpoint != "":
        is_valid = check_openai_llm(st.session_state.llm_api_model, cleaned_endpoint, api_key_val)
    st.session_state[valid_key] = is_valid
    CONFIG_STORE.put(key=valid_key, val={
        valid_key: is_valid,
    })
    save_current_llm_info()
    if is_valid:
        print("API key is valid")
    else:
        print("LLM API verification failed. Please verify provider settings / network access.")

def llm_configuration_page():
    llm_api_settings = st.container(border=True)
    with llm_api_settings:
        if option == "Ollama":
            st.subheader(t("llm.configure_for", provider="Ollama"))
            st.text_input(
                t("llm.ollama_endpoint"),
                key="ollama_endpoint",
                value=st.session_state.ollama_api_url,
                on_change=change_ollama_endpoint,
            )
            if ollama.is_alive():
                ollama.get_model_list()
                st.write(t("llm.ollama_running"))
                models = st.session_state.ollama_models if "ollama_models" in st.session_state else []
                if models and len(models) > 0:
                    default_index = 0
                    selected = st.session_state.ollama_model_selected if "ollama_model_selected" in st.session_state else None
                    if selected in models:
                        default_index = models.index(selected)
                    st.selectbox(
                        t("llm.local_llm"),
                        models,
                        index=default_index,
                        help=t('llm.ollama_help'),
                        on_change=change_ollama_model,
                        key='ollama_model_name',
                    )
                else:
                    st.warning(t("llm.no_ollama_models"))
            else:
                st.write(t("llm.ollama_not_running"))

            st.button(
                t("llm.refresh_models"),
                on_click=ollama.get_model_list,
                help="Refresh the list of available models from the Ollama API.",
            )
            
        else: # OpenAI, Zhipu, Moonshot, Deepseek
            st.subheader(t("llm.configure_for", provider=llm["provider"]))
            st.text_input(
                t("llm.base_url"),
                key="llm_api_endpoint",
                value=st.session_state[option + "_api_base"],
                on_change=change_llm_api_base,
            )
            st.text_input(
                t("llm.api_key"),
                key="llm_api_key",
                value=st.session_state[option + "_api_key"],
                type="password",
                on_change=change_llm_api_key,
            )
            st.selectbox(t("llm.choose_model"), llm['models'],
                        help='Choose LLMs API service',
                        on_change=change_llm_api_model,
                        key='llm_api_model',
                        index=llm['models'].index(st.session_state[option + "_model_selected"]),
            )

def show_llm_instance():
    create_llm_instance()
    if st.session_state.llm is not None:
        current_llm_info = CONFIG_STORE.get(key="current_llm_info")
        st.success(t("llm.current_instance", provider=current_llm_info["service_provider"], model=current_llm_info["model"]))
    else:
        st.warning(t("llm.no_instance"))

llm_configuration_page()

show_llm_instance()

st.caption(t("llm.provider_caption"))
st.caption(t("llm.second_caption"))
