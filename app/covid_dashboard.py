import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from snowflake.snowpark import Session
from datetime import datetime

# st.cache_data executa a função uma vez e salva o resultado para uso futuro.
@st.cache_data(show_spinner=False)
def buscar_paises():
    try:
        with st.spinner("Conectando ao Snowflake..."):
            session = Session.builder.configs(connection_parameters).create()
            session.sql("USE DATABASE COVID_DB").collect()
            session.sql("USE SCHEMA PUBLIC").collect()

            query = 'select distinct("location") as "location" from tb_dados_oxford'
            df_aux = session.sql(query).to_pandas()
            session.close()

            return df_aux
    except Exception as e:
        return pd.DataFrame()  # Retorna um DataFrame vazio em caso de erro

st.set_page_config(page_title="Covid Dashboard", layout="wide")

st.title("Dashboard Covid - Estatísticas sobre a pandemia 📊")

# Credenciais carregadas do secrets.toml
connection_parameters = {
    "user": st.secrets["snowflake"]["user"],
    "password": st.secrets["snowflake"]["password"],
    "account": st.secrets["snowflake"]["account"],
    "warehouse": st.secrets["snowflake"]["warehouse"],
    "database": "COVID_DB",
    "schema": "PUBLIC",
    "role": st.secrets["snowflake"]["role"]
}

url = "https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv"

st.sidebar.header("Controles")

if st.sidebar.button("🔄 Carregar/Atualizar Snowflake"):

    try:
        with st.spinner("Baixando dados do Covid..."):
            df = pd.read_csv(url)
            st.success(f"✅ Total de registros baixados {df.shape[0]}")

        with st.spinner("Enviando para Snowflake..."):
            session = Session.builder.configs(connection_parameters).create()
            session.sql("CREATE DATABASE IF NOT EXISTS COVID_DB").collect()
            session.sql("USE DATABASE COVID_DB").collect()
            session.sql("USE SCHEMA PUBLIC").collect()

            session.write_pandas(df, "TB_DADOS_OXFORD", auto_create_table=True, overwrite=True)
            session.close()

            st.success("✅ Dados atualizados no Snowflake!")
            st.balloons()

            # Limpa o cache para garantir que a próxima pesquisa busque a lista atualizada no banco
            st.cache_data.clear()

    except Exception as e:
        st.error(f"❌ Erro: {e}")

df_paises = buscar_paises()

if df_paises.empty:
    st.warning("👈 Clique em 'Carregar/Atualizar Snowflake' para iniciar.")
else:

    paises_disponiveis = df_paises['location'].unique().tolist()
    paises = st.sidebar.multiselect(
        "Selecione os países para análise", 
        paises_disponiveis, 
        default=['Brazil', 'United States', 'India', 'Germany', 'South Africa', 'Japan']
    )
    
    if len(paises) > 0:

        # Filtro de data inicial e final para análise
        data_ini = st.sidebar.date_input(
            "Data inicial", 
            value=datetime(2020, 1, 1), 
            min_value=datetime(2020, 1, 1),
            format="DD/MM/YYYY"
        )

        data_fim = st.sidebar.date_input(
            "Data final", 
            value=datetime.now(), 
            max_value=datetime.now(),
            format="DD/MM/YYYY"
        )

        if st.sidebar.button("📊 Carregar Dashboard"):
       
            try:
                with st.spinner("Conectando ao Snowflake..."):
                    session = Session.builder.configs(connection_parameters).create()
                    session.sql("USE DATABASE COVID_DB").collect()
                    session.sql("USE SCHEMA PUBLIC").collect()

                    df_ori = session.table("TB_DADOS_OXFORD").to_pandas()
                    session.close()

                    # Converter coluna de data

                    df_ori['date'] = pd.to_datetime(df_ori['date']).dt.date
                    
                    # Filtrando os países disponíveis na tabela

                    df_fil = df_ori[df_ori['location'].isin(paises) & (df_ori['date'] >= data_ini) & (df_ori['date'] <= data_fim)]

                    # Filtrando o último registro (data_max) de cada país com total_cases > 0
                    # KPIs

                    dfs_list = []

                    for pais in paises:

                        df_fil_pais = df_fil[(df_fil['location'] == pais)]
  
                        if not df_fil_pais.empty: 
                            dados = {
                                'location': [pais],
                                'total_cases': [df_fil_pais['total_cases'].max()],
                                'total_deaths': [df_fil_pais['total_deaths'].max()],
                                'population': [df_fil_pais['population'].max()],
                                'people_vaccinated': [df_fil_pais['people_vaccinated'].max()],
                                'total_vaccinations': [df_fil_pais['total_vaccinations'].max()]
                            }

                            df_aux = pd.DataFrame(dados)
                            dfs_list.append(df_aux)
  
                    if dfs_list:
                        df_kpi = pd.concat(dfs_list, ignore_index=True)            

                    # Passando os dataframes para o session_state
                    st.session_state["df"] = (df_fil, df_kpi)            

            except Exception as e:
                st.error(f"❌ Erro ao carregar: {e}")
                st.error(f"Detalhes: {str(e)}")

if 'df' in st.session_state:

    df_fil, df_kpi = st.session_state["df"]

    if 'date' in df_fil.columns:
        data_min = df_fil['date'].min()
        data_max = df_fil['date'].max()
        dias = (data_max - data_min).days

        data_min_str = data_min.strftime("%d/%m/%Y")
        data_max_str = data_max.strftime("%d/%m/%Y")

        st.subheader(f"Período de {data_min_str} até {data_max_str} - {dias} dias")
    else:
        st.subheader("Período N/A")

    st.divider()

    # KPIs
    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric("População", f"{df_kpi['population'].sum():,.0f}".replace(",", "."))

    with col2:
        st.metric("Total de casos", f"{df_kpi['total_cases'].sum():,.0f}".replace(",", "."))

    with col3:
        st.metric("Casos pela população", f"{(df_kpi['total_cases'].sum() / df_kpi['population'].sum() * 100):,.2f}%".replace(",", "."))

    with col4:
        st.metric("Total de mortes", f"{df_kpi['total_deaths'].sum():,.0f}".replace(",", "."))

    with col5:
        st.metric("Mortalidade (casos/mortes)", f"{(df_kpi['total_deaths'].sum() / df_kpi['total_cases'].sum() * 100):,.2f}%".replace(",", "."))

    st.divider()

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["📈 Casos confirmados", "📊 Óbitos", "📊 Vacinados", "✨ População x Casos confirmados", "📋 Dados Brutos", "📋 Consultas"])

    with tab1:
        
        st.subheader("Análise de casos confirmados")

        if 'date' in df_fil.columns:

            df_temp = df_fil.copy()
            df_temp['mes'] = pd.to_datetime(df_temp['date']).dt.to_period('M').astype(str)

            col1, col2 = st.columns(2)

            with col1:
                casos_dia = df_temp.groupby('date')['total_cases'].sum().reset_index(name='total_cases')
                fig1 = px.line(casos_dia, x='date', y='total_cases',
                              title='Evolução de casos por dia',
                              labels={'date': 'Data', 'total_cases': 'Quantidade'})
                fig1.update_traces(line_color='#1f77b4', line_width=2)
                st.plotly_chart(fig1, width='content')

            with col2:
                casos_mes = df_temp.groupby('mes')['new_cases'].sum().reset_index(name='new_cases')
                fig2 = px.bar(casos_mes, x='mes', y='new_cases',
                             title='Casos por mês',
                             labels={'mes': 'Mês', 'new_cases': 'Quantidade'})
                fig2.update_traces(marker_color='#2ca02c')
                st.plotly_chart(fig2, width='content')

        else:
            st.warning("Coluna de data não encontrada para análise de casos confirmados")

    with tab2:
        
        st.subheader("Comparação do total de óbitos")

        if 'total_deaths' in df_kpi.columns:
            
            col1, col2 = st.columns(2)

            obi_pais = df_kpi.groupby('location')['total_deaths'].sum().reset_index()                

            with col1:
                fig1 = px.pie(obi_pais, values='total_deaths', names='location',
                             title='Óbitos por País',
                             hole=0.4)
                st.plotly_chart(fig1, width='content')

            with col2:
                fig2 = px.bar(obi_pais, x='location', y='total_deaths',
                             title='Óbitos por País',
                             labels={'location': 'País', 'total_deaths': 'Quantidade'})
                fig2.update_traces(marker_color='#d62728')
                st.plotly_chart(fig2, width='content')

            obi_pais.columns = ['País', 'Óbitos']
            st.dataframe(obi_pais.style.background_gradient(subset=['Óbitos'], cmap='Blues'),
                        width='stretch')
        else:
            st.warning("Coluna País não encontrada")

    with tab3:
        
        st.subheader("Proporção de pessoas vacinadas (1 dose)")

        if 'people_vaccinated' in df_kpi.columns:

            col1, col2 = st.columns(2)

            vac_pais = df_kpi.groupby('location')['people_vaccinated'].sum().reset_index()                

            with col1:
                fig1 = px.pie(vac_pais, values='people_vaccinated', names='location',
                             title='Vacinação por País',
                             hole=0.4)
                st.plotly_chart(fig1, width='content')

            with col2:
                fig2 = px.bar(vac_pais, x='location', y='people_vaccinated',
                             title='Vacinação por País',
                             labels={'location': 'País', 'people_vaccinated': 'Quantidade'})
                fig2.update_traces(marker_color='#d62728')
                st.plotly_chart(fig2, width='content')

            vac_pais.columns = ['País', 'Vacinação (1 dose)']
            st.dataframe(vac_pais.style.background_gradient(subset=['Vacinação (1 dose)'], cmap='Blues'),
                        width='stretch')
        else:
            st.warning("Coluna País não encontrada")

    with tab4:
        
        st.subheader("Relação entre população e total de casos (dispersão)")

        fig1 = px.scatter(df_kpi, 
                      x='population', 
                      y='total_cases',
                      hover_name='location',      # Mostra o nome do país ao passar o mouse
                      title='Relação entre População e Total de Casos de COVID',
                      color='location',           # Dá uma cor diferente para cada país
                      labels={'population': 'População', 'total_cases': 'Total de Casos'})    

        st.plotly_chart(fig1, width='content')        

    with tab5:
        
        st.subheader("Dados Brutos")

        col1, col2 = st.columns(2)

        with col1:
            df_filtered = df_fil

        with col2:
            num_linhas = st.slider("Linhas a exibir", 10, 1000, 100)

        st.dataframe(df_filtered.head(num_linhas), width='content')

        csv = df_filtered.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Download CSV",
            data=csv,
            file_name=f'covid_data_{datetime.now().strftime("%Y%m%d")}.csv',
            mime='text/csv',
        )

    with tab6:
        
        #st.subheader("Consultas SQL")

        col1, = st.columns(1)

        with col1:
            
            query_input = st.text_area("Digite sua consulta SQL", height=150, value="SELECT * FROM TB_DADOS_OXFORD LIMIT 10;")

            if st.button("Executar consulta"):

                try:
                    with st.spinner("Executando consulta..."):
                        session = Session.builder.configs(connection_parameters).create()
                        session.sql("USE DATABASE COVID_DB").collect()
                        session.sql("USE SCHEMA PUBLIC").collect()

                        df_query = session.sql(query_input).to_pandas()
                        session.close()

                except Exception as e:
                    st.error(f"❌ Erro ao executar a consulta: {e}")

                st.dataframe(df_query, width='content')

                csv_query = df_query.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📥 Download CSV da Consulta",
                    data=csv_query,
                    file_name=f'consulta_covid_{datetime.now().strftime("%Y%m%d")}.csv',
                    mime='text/csv',
                )

